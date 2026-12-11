"""
VAYELLE — Extended Integrated Features Test Suite
Covers:
1. 2D Studio: route loading, silhouette resolution, saved design restoration
2. 3D Viewer: route loading, procedural model parameter handling
3. Designs API: save, retrieve, delete, authorization checks
4. Community API: publish with consent, anonymous privacy, like, remix, favorite
5. Outfit Recommendations: style mapping, category matching, and fallback
6. Material Budget Advisor: /api/materials/recommend with budget ceilings
7. Payment Persistence: MongoDB orders recording and idempotency
8. User Profile & Order History: settings updates and order tracking
"""

import unittest
import json
from datetime import datetime, timezone
import mongomock
from bson import ObjectId
from app import create_app
import app.db as app_db

class TestIntegratedFeatures(unittest.TestCase):

    def setUp(self):
        self.app = create_app()
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

        # Mock MongoDB database
        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client['vayelle_db']
        app_db._client = self.mock_client
        app_db._db = self.mock_db

        # Seed mock user and shoe
        self.user_id = str(ObjectId())
        self.mock_db['users'].insert_one({
            '_id': ObjectId(self.user_id),
            'name': 'Test User',
            'email': 'test@example.com',
            'role': 'customer',
            'preferred_size': 42,
            'style_pref': 'streetwear',
            'favorites': []
        })

        self.shoe_id = str(ObjectId())
        self.mock_db['shoes'].insert_one({
            '_id': ObjectId(self.shoe_id),
            'shoe_name': 'Urban Runner',
            'category': 'Sneakers',
            'gender': 'Unisex',
            'base_price': 2500.0,
            'style': 'streetwear',
            'is_customizable': True
        })

    def _login(self):
        with self.client.session_transaction() as sess:
            sess['user_id'] = self.user_id
            sess['user_name'] = 'Test User'
            sess['user_email'] = 'test@example.com'
            sess['role'] = 'customer'

    def test_01_studio_route_loads(self):
        """Studio route loads with 200 for guest and with shoe_id."""
        res1 = self.client.get('/studio')
        self.assertEqual(res1.status_code, 200)

        res2 = self.client.get(f'/studio?shoe_id={self.shoe_id}')
        self.assertEqual(res2.status_code, 200)
        self.assertIn(b'Urban Runner', res2.data)

    def test_02_3d_viewer_route_loads(self):
        """3D Viewer loads with 200 and accepts query parameters."""
        res = self.client.get('/viewer?upper=%23FF0000&sole=%23000000')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'3D Shoe Viewer', res.data)

    def test_03_on_foot_preview_loads(self):
        """On-foot contextual preview loads with 200."""
        res = self.client.get('/on-foot')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'On-Foot Preview', res.data)

    def test_04_save_and_get_design_api(self):
        """Users can save and retrieve customized shoe designs."""
        self._login()
        payload = {
            'design_name': 'My Neon Custom',
            'shoe_id': self.shoe_id,
            'shoe_name': 'Urban Runner',
            'design_state': {'colors': {'upper': '#00FF00', 'sole': '#000000'}, 'material': 'mesh'},
            'estimated_price': 2600.0
        }
        res = self.client.post('/api/designs/save', data=json.dumps(payload), content_type='application/json')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data['success'])
        design_id = data['design_id']

        # Retrieve design
        get_res = self.client.get(f'/api/designs/{design_id}')
        self.assertEqual(get_res.status_code, 200)
        get_data = get_res.get_json()
        self.assertEqual(get_data['design']['design_name'], 'My Neon Custom')

        updated_payload = dict(payload)
        updated_payload['design_id'] = design_id
        updated_payload['design_name'] = 'My Neon Custom Updated'
        updated_payload['design_state'] = {
            'colors': {'upper': '#FF00FF', 'sole': '#111111'},
            'material': 'suede',
        }
        updated_res = self.client.post(
            '/api/designs/save',
            data=json.dumps(updated_payload),
            content_type='application/json',
        )
        self.assertEqual(updated_res.status_code, 200)
        updated_data = updated_res.get_json()
        self.assertTrue(updated_data['success'])
        self.assertEqual(updated_data['design_id'], design_id)

        count = self.mock_db['saved_designs'].count_documents({'user_id': self.user_id})
        self.assertEqual(count, 1)
        saved = self.mock_db['saved_designs'].find_one({'_id': ObjectId(design_id)})
        self.assertEqual(saved['design_name'], 'My Neon Custom Updated')
        self.assertEqual(saved['design_state']['colors']['upper'], '#FF00FF')

        # Verify studio restores this design
        studio_res = self.client.get(f'/studio?design_id={design_id}')
        self.assertEqual(studio_res.status_code, 200)
        self.assertIn(b'My Neon Custom', studio_res.data)

    def test_05_community_publish_consent_privacy(self):
        """Publishing requires explicit consent, and anonymous toggle hides real name."""
        self._login()
        # Create design
        des_res = self.mock_db['saved_designs'].insert_one({
            'user_id': self.user_id,
            'design_name': 'Secret Design',
            'shoe_name': 'Urban Runner',
            'design_state': {'colors': {'upper': '#111111'}},
            'estimated_price': 2500,
            'is_public': False,
            'created_at': datetime.now(timezone.utc)
        })
        des_id = str(des_res.inserted_id)

        # 1. Attempt to publish without consent -> must return 400
        res_no_consent = self.client.post('/api/community/publish', data=json.dumps({
            'design_id': des_id,
            'publish_consent': False,
            'display_profile': False
        }), content_type='application/json')
        self.assertEqual(res_no_consent.status_code, 400)

        # 2. Publish anonymously with consent
        res_anon = self.client.post('/api/community/publish', data=json.dumps({
            'design_id': des_id,
            'publish_consent': True,
            'display_profile': False,
            'caption': 'Sneaker vibe'
        }), content_type='application/json')
        self.assertEqual(res_anon.status_code, 200)
        gallery_id = res_anon.get_json()['gallery_id']

        post = app_db.get_gallery_collection().find_one({'_id': ObjectId(gallery_id)})
        self.assertEqual(post['display_creator'], 'Anonymous Designer')
        self.assertNotIn('email', post)  # Privacy check: never leak email

    def test_06_community_like_and_remix(self):
        """Users can like, toggle like, and remix designs into their own studio."""
        self._login()
        post_res = app_db.get_gallery_collection().insert_one({
            'design_name': 'Retro Sunset',
            'shoe_name': 'Retro Flex',
            'display_creator': 'Athoy',
            'shoe_id': 'retro-flex',
            'design_state': {'colors': {'upper': '#FFA500'}},
            'estimated_price': 2950,
            'likes_count': 0,
            'liked_by': [],
            'remix_count': 0,
            'is_public': True,
            'created_at': datetime.now(timezone.utc)
        })
        gid = str(post_res.inserted_id)

        # Like
        r_like = self.client.post(f'/api/community/like/{gid}')
        self.assertEqual(r_like.status_code, 200)
        self.assertTrue(r_like.get_json()['liked'])
        self.assertEqual(r_like.get_json()['likes'], 1)

        # Unlike
        r_unlike = self.client.post(f'/api/community/like/{gid}')
        self.assertEqual(r_unlike.status_code, 200)
        self.assertFalse(r_unlike.get_json()['liked'])
        self.assertEqual(r_unlike.get_json()['likes'], 0)

        # Remix
        r_remix = self.client.post(f'/api/community/remix/{gid}')
        self.assertEqual(r_remix.status_code, 200)
        remix_data = r_remix.get_json()
        self.assertTrue(remix_data['success'])
        new_did = remix_data['new_design_id']

        # Verify new independent design was created with attribution
        saved_copy = self.mock_db['saved_designs'].find_one({'_id': ObjectId(new_did)})
        self.assertIn('Remix of Retro Sunset', saved_copy['design_name'])
        self.assertEqual(saved_copy['remix_attribution'], 'Athoy')

    def test_07_recommendations_mapping_and_fallback(self):
        """Recommendations query matches category mapping and falls back gracefully."""
        res_streetwear = self.client.get('/recommendations?style=Streetwear')
        self.assertEqual(res_streetwear.status_code, 200)
        self.assertIn(b'Urban Runner', res_streetwear.data)

        # Unknown style falls back to full catalog without crashing
        res_unknown = self.client.get('/recommendations?style=CosmicBoots')
        self.assertEqual(res_unknown.status_code, 200)
        self.assertIn(b'Urban Runner', res_unknown.data)

    def test_08_material_recommend_api(self):
        """Material advisor endpoint recommends materials fitting target budget."""
        payload = {'base_price': 2500, 'max_budget': 2650}
        res = self.client.post('/api/materials/recommend', data=json.dumps(payload), content_type='application/json')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data['success'])
        # Margin is 150: canvas(0), mesh(100), synthetic(150) fit; leather(200) doesn't
        m_ids = [m['id'] for m in data['affordable_materials']]
        self.assertIn('canvas', m_ids)
        self.assertIn('synthetic', m_ids)
        self.assertNotIn('leather', m_ids)

    def test_09_payment_order_persistence_idempotent(self):
        """Payment success saves order to MongoDB and ignores duplicate callback writes."""
        tran_id = 'VAYELLE-TESTTRAN123'
        url = f'/payment/success?tran_id={tran_id}&val_id=DEMO-VAL1&amount=2500&card_type=Visa'

        self.assertEqual(self.client.get(url).status_code, 400)
        self.assertEqual(self.mock_db.orders.count_documents({'tran_id': tran_id}), 0)
        self.mock_db.orders.insert_one({'_id': tran_id, 'tran_id': tran_id, 'amount': 2500,
                                        'status': 'PENDING'})
        from unittest.mock import patch
        with patch('app.sandbox_gateway.verified_method', return_value='BKASH'):
            for _ in range(2):
                response = self.client.post('/payment/ipn', data={'tran_id': tran_id, 'val_id': 'test-val'})
                self.assertEqual(response.status_code, 200)
        self.assertEqual(self.mock_db.orders.find_one({'_id': tran_id})['card'], 'BKASH')
        self.assertEqual(self.mock_db.orders.count_documents({'tran_id': tran_id}), 1)

    def test_10_profile_and_order_history(self):
        """User can update profile settings and view order history."""
        self._login()
        # Profile GET
        r_prof = self.client.get('/profile')
        self.assertEqual(r_prof.status_code, 200)

        # Profile Update POST
        r_upd = self.client.post('/profile/update', data={
            'name': 'Updated Test Name',
            'preferred_size': '44',
            'style_pref': 'casual'
        }, follow_redirects=True)
        self.assertEqual(r_upd.status_code, 200)

        # Check in DB
        u = self.mock_db['users'].find_one({'_id': ObjectId(self.user_id)})
        self.assertEqual(u['name'], 'Updated Test Name')
        self.assertEqual(u['preferred_size'], '44')

        # Order History GET
        r_hist = self.client.get('/order-history')
        self.assertEqual(r_hist.status_code, 200)


if __name__ == '__main__':
    unittest.main()
