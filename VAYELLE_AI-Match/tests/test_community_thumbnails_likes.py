"""
Focused tests for Community Design Showcase:
1. Dynamic customized shoe thumbnails captured on save, rendered on My Designs
   and Community Gallery / Detail, persisted across page refreshes, preserved on
   updates, and carried over on publish and remix.
2. Community Likes toggle (like/unlike), duplicate prevention per user, MongoDB
   persistence across refreshes, unauthenticated block, and Most Liked sorting.
"""

import base64
import io
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import mongomock
from bson import ObjectId
from PIL import Image

from app import create_app
import app.db as app_db


def _sample_jpeg_data_url(color=(210, 45, 70)) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color=color).save(buf, format="JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class TestCommunityThumbnailsAndLikes(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client["vayelle_db"]
        self.orig_client = app_db._client
        self.orig_db = app_db._db
        self.orig_check = app_db.check_db_connection

        app_db._client = self.mock_client
        app_db._db = self.mock_db
        app_db.check_db_connection = lambda: (True, "Mock DB connected")

        self.user1_id = str(ObjectId())
        self.user2_id = str(ObjectId())
        self.mock_db["users"].insert_many([
            {"_id": ObjectId(self.user1_id), "name": "Alice", "email": "alice@vayelle.test", "role": "customer"},
            {"_id": ObjectId(self.user2_id), "name": "Bob", "email": "bob@vayelle.test", "role": "customer"},
        ])
        self.created_thumb_files = []

    def tearDown(self):
        app_db._client = self.orig_client
        app_db._db = self.orig_db
        app_db.check_db_connection = self.orig_check
        for path in self.created_thumb_files:
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _login(self, user_id, name, email):
        with self.client.session_transaction() as sess:
            sess["user_id"] = user_id
            sess["user_name"] = name
            sess["user_email"] = email
            sess["role"] = "customer"

    def test_01_studio_captures_thumbnail_on_save(self):
        resp = self.client.get("/studio")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("function captureStudioDesignThumbnail()", html)
        self.assertIn("preview_image: previewImage", html)

    def test_02_save_publish_remix_thumbnails_persist_across_reloads(self):
        self._login(self.user1_id, "Alice", "alice@vayelle.test")
        cloud_url = "https://res.cloudinary.com/demo/image/upload/v1/vayelle/design_thumbnails/vayelle-runner_abc123.jpg"

        with patch("app.cloudinary_service.is_cloudinary_configured", return_value=True), \
             patch("app.cloudinary_service.upload_design_thumbnail", return_value=({"secure_url": cloud_url, "public_id": "vayelle/design_thumbnails/vayelle-runner_abc123"}, None)):
            save_resp = self.client.post(
                "/api/designs/save",
                json={
                    "design_name": "Crimson Runner",
                    "shoe_id": "vayelle-runner",
                    "shoe_name": "VAYELLE Runner",
                    "design_state": {"colors": {"upper": "#D22D46"}, "material": "leather", "sole": "flat", "decos": []},
                    "estimated_price": 3700,
                    "preview_image": _sample_jpeg_data_url(),
                },
            )
        self.assertEqual(save_resp.status_code, 200)
        save_data = save_resp.get_json()
        self.assertTrue(save_data["success"])
        self.assertEqual(save_data["thumbnail_url"], cloud_url)
        design_id = save_data["design_id"]

        # Subsequent update without preview_image must preserve existing thumbnail_url
        upd_resp = self.client.post(
            "/api/designs/save",
            json={
                "design_id": design_id,
                "design_name": "Crimson Runner v2",
                "shoe_id": "vayelle-runner",
                "shoe_name": "VAYELLE Runner",
                "design_state": {"colors": {"upper": "#D22D46"}, "material": "leather", "sole": "flat", "decos": []},
                "estimated_price": 3700,
            },
        )
        self.assertEqual(upd_resp.status_code, 200)
        stored = self.mock_db["saved_designs"].find_one({"_id": ObjectId(design_id)})
        self.assertEqual(stored["thumbnail_url"], cloud_url)

        # My Designs displays the stored design-specific thumbnail across refreshes
        my_resp = self.client.get("/my-designs")
        self.assertEqual(my_resp.status_code, 200)
        my_html = my_resp.get_data(as_text=True)
        self.assertIn(cloud_url, my_html)

        # Publish copies thumbnail_url into gallery_posts and renders in Community + Detail
        pub_resp = self.client.post(
            "/api/community/publish",
            json={"design_id": design_id, "publish_consent": True, "display_profile": True, "caption": "My custom colorway"},
        )
        self.assertEqual(pub_resp.status_code, 200)
        gallery_id = pub_resp.get_json()["gallery_id"]
        self.assertEqual(pub_resp.get_json()["thumbnail_url"], cloud_url)

        comm_resp = self.client.get("/community")
        self.assertEqual(comm_resp.status_code, 200)
        self.assertIn(cloud_url, comm_resp.get_data(as_text=True))

        detail_resp = self.client.get(f"/community/design/{gallery_id}")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertIn(cloud_url, detail_resp.get_data(as_text=True))

        # Remix preserves thumbnail_url on the remixed copy
        self._login(self.user2_id, "Bob", "bob@vayelle.test")
        remix_resp = self.client.post(f"/api/community/remix/{gallery_id}")
        self.assertEqual(remix_resp.status_code, 200)
        remix_id = remix_resp.get_json()["new_design_id"]
        remixed_doc = self.mock_db["saved_designs"].find_one({"_id": ObjectId(remix_id)})
        self.assertEqual(remixed_doc["thumbnail_url"], cloud_url)

    def test_03_likes_toggle_persistence_dedup_and_most_liked_sorting(self):
        now = datetime.now(timezone.utc)
        p1_id = ObjectId()
        p2_id = ObjectId()
        self.mock_db["gallery_posts"].insert_many([
            {
                "_id": p1_id,
                "design_name": "Older Popular Design",
                "display_creator": "Alice",
                "likes_count": 0,
                "liked_by": [],
                "remix_count": 0,
                "is_public": True,
                "created_at": now - timedelta(hours=2),
            },
            {
                "_id": p2_id,
                "design_name": "Newer Less Liked Design",
                "display_creator": "Bob",
                "likes_count": 0,
                "liked_by": [],
                "remix_count": 3,
                "is_public": True,
                "created_at": now,
            },
        ])

        # Unauthenticated like is rejected
        r_anon = self.client.post(f"/api/community/like/{p1_id}")
        self.assertIn(r_anon.status_code, (302, 401))

        # User 1 likes p1 -> count=1
        self._login(self.user1_id, "Alice", "alice@vayelle.test")
        r1 = self.client.post(f"/api/community/like/{p1_id}")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.get_json(), {"success": True, "liked": True, "likes": 1})

        # User 2 likes p1 -> count=2 (same user cannot push it higher by re-liking; re-clicking toggles off)
        self._login(self.user2_id, "Bob", "bob@vayelle.test")
        r2 = self.client.post(f"/api/community/like/{p1_id}")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json(), {"success": True, "liked": True, "likes": 2})

        # Verify MongoDB persistence
        db_p1 = self.mock_db["gallery_posts"].find_one({"_id": p1_id})
        self.assertEqual(db_p1["likes_count"], 2)
        self.assertEqual(set(db_p1["liked_by"]), {self.user1_id, self.user2_id})

        # User 2 unlikes p1 -> count=1
        r2_off = self.client.post(f"/api/community/like/{p1_id}")
        self.assertEqual(r2_off.status_code, 200)
        self.assertEqual(r2_off.get_json(), {"success": True, "liked": False, "likes": 1})

        # Most Liked (?sort=popular) orders p1 (1 like) ahead of p2 (0 likes) even though p2 is newer
        pop_resp = self.client.get("/community?sort=popular")
        self.assertEqual(pop_resp.status_code, 200)
        pop_html = pop_resp.get_data(as_text=True)
        self.assertLess(pop_html.index("Older Popular Design"), pop_html.index("Newer Less Liked Design"))

        # Default Latest puts Newer ahead of Older
        latest_resp = self.client.get("/community")
        latest_html = latest_resp.get_data(as_text=True)
        self.assertLess(latest_html.index("Newer Less Liked Design"), latest_html.index("Older Popular Design"))

        # Most Remixed (?sort=remix) puts p2 (3 remixes) ahead of p1 (0 remixes)
        remix_resp = self.client.get("/community?sort=remix")
        remix_html = remix_resp.get_data(as_text=True)
        self.assertLess(remix_html.index("Newer Less Liked Design"), remix_html.index("Older Popular Design"))

    def test_04_templates_avoid_store_collision_and_broken_css_vars(self):
        post_id = ObjectId()
        self.mock_db["gallery_posts"].insert_one({
            "_id": post_id,
            "design_name": "Editorial Runner",
            "display_creator": "Alice",
            "likes_count": 2,
            "liked_by": [],
            "remix_count": 1,
            "is_public": True,
            "created_at": datetime.now(timezone.utc),
        })

        self._login(self.user1_id, "Alice", "alice@vayelle.test")

        for url in ("/community", f"/community/design/{post_id}"):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            html = resp.get_data(as_text=True)
            self.assertIn("function toggleCommunityLike", html)
            self.assertNotIn("function toggleLike(", html)
            self.assertNotIn("var(--surface)", html)
            self.assertNotIn("var(--border)", html)

        my_resp = self.client.get("/my-designs")
        self.assertEqual(my_resp.status_code, 200)
        my_html = my_resp.get_data(as_text=True)
        for token in ('id="publishModal"', 'id="publishCaption"', 'id="publishConsent"', 'id="displayProfile"', 'id="publishCancelBtn"', 'id="publishSubmitBtn"'):
            self.assertIn(token, my_html)
        self.assertNotIn("var(--surface)", my_html)
        self.assertNotIn("var(--border)", my_html)
        self.assertNotIn('class="form-control"', my_html)


if __name__ == "__main__":
    unittest.main()
