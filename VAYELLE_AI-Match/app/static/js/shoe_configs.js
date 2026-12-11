/* VAYELLE shoe configurations. Defaults preserve source GLB material albedo. */
var VAYELLE_SHOE_CONFIGS = {
  "vayelle-runner": {
    "modelPath": "/static/models/sneaker/ctar0403_shoe.glb",
    "category": "sneaker",
    "silhouette2D": "runner",
    "supportsSoleProfile": false,
    "heelDirectionX": 1,
    "displayName": "VAYELLE Runner",
    "draco": true,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0.1,
      0
    ],
    "components": {
      "Main_Body": {
        "label": "Upper",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "Sole": {
        "label": "Sole",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "Laces": {
        "label": "Laces",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "Flap": {
        "label": "Tongue",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "Tag": {
        "label": "Tag",
        "identifyBy": "material",
        "default": "#E7E7E7"
      },
      "Insole": {
        "label": "Insole",
        "identifyBy": "material",
        "default": "#E7E7E7"
      },
      "Main_Shoe_Inside": {
        "label": "Lining",
        "identifyBy": "material",
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {
      "upper": "Main_Body",
      "sole": "Sole",
      "laces": "Laces",
      "toe": "Flap",
      "heel": "Main_Shoe_Inside",
      "stripe": "Tag"
    },
    "brandingNote": "Nike Air Force Right node naming — private academic prototype only",
    "supportsSurfaceMaterial": true,
    "capabilities": {
      "surfaceMaterials": true
    },
    "defaultMaterial": "mesh"
  },
  "cloud-street": {
    "modelPath": "/static/models/sneaker/natali_pp_model.glb",
    "category": "sneaker",
    "silhouette2D": "street",
    "supportsSoleProfile": false,
    "heelDirectionX": -1,
    "displayName": "Cloud Street",
    "draco": true,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0.1,
      0
    ],
    "components": {
      "mesh": {
        "label": "Upper",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "sole": {
        "label": "Sole",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "laces": {
        "label": "Laces",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "caps": {
        "label": "Toe Caps",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "inner": {
        "label": "Lining",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "stripes": {
        "label": "Stripes",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "band": {
        "label": "Collar Band",
        "identifyBy": "material",
        "default": "#FFFFFF"
      },
      "patch": {
        "label": "Heel Patch",
        "identifyBy": "material",
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {
      "upper": "mesh",
      "sole": "sole",
      "laces": "laces",
      "toe": "caps",
      "heel": "inner",
      "stripe": "stripes"
    },
    "supportsSurfaceMaterial": true,
    "capabilities": {
      "surfaceMaterials": true
    },
    "defaultMaterial": "mesh"
  },
  "vayelle-heel": {
    "modelPath": "/static/models/heel/clover_heel.glb",
    "category": "heel",
    "silhouette2D": "heel",
    "supportsSoleProfile": false,
    "displayName": "VAYELLE Heel",
    "draco": true,
    "webp": true,
    "cameraPos": [
      0,
      1.2,
      4
    ],
    "cameraTarget": [
      0,
      0.5,
      0
    ],
    "hiddenNodes": [
      "shadow_plane"
    ],
    "components": {
      "body": {
        "label": "Upper + Heel",
        "identifyBy": "node",
        "default": "#C90023"
      },
      "sole": {
        "label": "Sole",
        "identifyBy": "node",
        "default": "#111111"
      },
      "inner_base": {
        "label": "Insole",
        "identifyBy": "node",
        "default": "#E7B39C"
      },
      "inner_side": {
        "label": "Lining",
        "identifyBy": "node",
        "default": "#E7E7E7"
      }
    },
    "legacyMap": {
      "upper": "body",
      "sole": "sole",
      "heel": "body",
      "toe": "inner_base",
      "laces": "inner_side",
      "stripe": "inner_side"
    },
    "notes": "Heel stem fused into body. Renders a pair of shoes.",
    "supportsSurfaceMaterial": true,
    "capabilities": {
      "surfaceMaterials": true
    },
    "defaultMaterial": "leather"
  },
  "vayelle-atelier": {
    "modelPath": "/static/models/customizer_shoe.glb",
    "category": "sneaker",
    "silhouette2D": "runner",
    "supportsSoleProfile": true,
    "soleAxis": "z",
    "heelDirection": 1,
    "displayName": "VAYELLE Atelier",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0.05,
      0
    ],
    "hiddenNodes": [
      "NikeLogo1",
      "NikeLogo2",
      "AIr_Max_Logo_1",
      "AIr_Max_Logo_2",
      "Camera",
      "Point",
      "Point001"
    ],
    "components": {
      "upper": {
        "label": "Main Upper",
        "identifyBy": "material",
        "matchNames": [
          "Upper"
        ],
        "default": "#FFFFFF"
      },
      "sole": {
        "label": "Outsole",
        "identifyBy": "material",
        "matchNames": [
          "Middle Sole",
          "Middle Sole.001",
          "Bottum Sole"
        ],
        "default": "#016A75",
        "preserveOriginal": true
      },
      "toe": {
        "label": "Toe Overlay",
        "identifyBy": "material",
        "matchNames": [
          "SIDEDESIGN",
          "SIDEDESIGN.001"
        ],
        "default": "#FFFFFF",
        "preserveOriginal": true
      },
      "heel": {
        "label": "Heel Counter",
        "identifyBy": "material",
        "matchNames": [
          "BottumBack"
        ],
        "default": "#006A74"
      },
      "laces": {
        "label": "Laces & Eyelets",
        "identifyBy": "material",
        "matchNames": [
          "Upper.002"
        ],
        "default": "#FFFFFF"
      },
      "stripe": {
        "label": "Side Detail",
        "identifyBy": "material",
        "matchNames": [
          "Back(Brick)"
        ],
        "default": "#005158"
      },
      "Rings": {
        "label": "Metal Eyelets",
        "identifyBy": "node",
        "default": "#4F938D"
      },
      "Hook": {
        "label": "Lace Hardware",
        "identifyBy": "node",
        "default": "#4F938D"
      },
      "Stitches": {
        "label": "Stitching",
        "identifyBy": "node",
        "default": "#BCC8C3"
      }
    },
    "legacyMap": {
      "upper": "upper",
      "sole": "sole",
      "toe": "toe",
      "heel": "heel",
      "laces": "laces",
      "stripe": "stripe"
    },
    "notes": "Nine editable component groups including separate metal eyelets, lace hardware and stitching. Original Codrops/Kyle Wetton source asset; logos are hidden. Academic prototype only; retain attribution and review license before public or commercial use.",
    "supportsSurfaceMaterial": true,
    "capabilities": {
      "surfaceMaterials": true
    },
    "defaultMaterial": "mesh"
  },
  "vayelle-court": {
    "modelPath": "/static/models/sneaker.glb",
    "category": "sneaker",
    "silhouette2D": "runner",
    "supportsSoleProfile": false,
    "displayName": "VAYELLE Court",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0.05,
      0
    ],
    "singleSurface": true,
    "components": {
      "phong1SG": {
        "label": "Full Shoe Surface",
        "identifyBy": "material",
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {
      "upper": "phong1SG"
    },
    "notes": "The GLB is a single surface mesh. Its overall finish is editable; independent sole/panel colors and sole profiles are not supported by this asset.",
    "supportsSurfaceMaterial": true,
    "capabilities": {
      "surfaceMaterials": true
    },
    "defaultMaterial": "synthetic"
  },
  "imported-adidas_etrusco_libero": {
    "modelPath": "/static/models/imported/adidas_etrusco_libero.glb",
    "category": "formal",
    "displayName": "Adidas Etrusco Libero",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": true,
    "components": {
      "part_1": {
        "label": "Material 0",
        "identifyBy": "material",
        "matchNames": [
          "material_0"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "leather"
  },
  "imported-air_jordan_1": {
    "modelPath": "/static/models/imported/air_jordan_1.glb",
    "category": "sneakers",
    "displayName": "Air Jordan 1",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_1": {
        "label": "Shoe",
        "identifyBy": "material",
        "matchNames": [
          "shoe"
        ],
        "default": "#FFFFFF"
      },
      "part_2": {
        "label": "Shoelace",
        "identifyBy": "material",
        "matchNames": [
          "shoelace"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "mesh"
  },
  "imported-ankle_strap_sandal_high_heels": {
    "modelPath": "/static/models/imported/ankle_strap_sandal_high_heels.glb",
    "category": "heels",
    "displayName": "Ankle Strap Sandal High Heels",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": true,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_1": {
        "label": "Velvet Black",
        "identifyBy": "material",
        "matchNames": [
          "Velvet_Black"
        ],
        "default": "#E7E7E7"
      },
      "part_2": {
        "label": "Toppiece 001",
        "identifyBy": "material",
        "matchNames": [
          "toppiece.001"
        ],
        "default": "#1B1916"
      },
      "part_4": {
        "label": "Black Cushion",
        "identifyBy": "material",
        "matchNames": [
          "black_cushion"
        ],
        "default": "#0C0C0C"
      },
      "part_5": {
        "label": "Gold Text",
        "identifyBy": "material",
        "matchNames": [
          "gold_text"
        ],
        "default": "#B2A154"
      },
      "sole": {
        "label": "Outsole",
        "identifyBy": "material",
        "matchNames": [
          "outsole_black"
        ],
        "default": "#000000"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": true,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "soleAxis": "z",
    "heelDirection": 1,
    "defaultMaterial": "leather"
  },
  "imported-caged_heels_v1": {
    "modelPath": "/static/models/imported/caged_heels_v1.glb",
    "category": "heels",
    "displayName": "Caged Heels V1",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": true,
    "components": {
      "part_1": {
        "label": "Heels V1",
        "identifyBy": "material",
        "matchNames": [
          "Heels_V1"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "leather"
  },
  "imported-cat_shoe_-_left": {
    "modelPath": "/static/models/imported/cat_shoe_-_left.glb",
    "category": "sneakers",
    "displayName": "Cat Shoe   Left",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": true,
    "components": {
      "part_1": {
        "label": "Material 0",
        "identifyBy": "material",
        "matchNames": [
          "material_0"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "mesh"
  },
  "imported-chain_strap_high_heels": {
    "modelPath": "/static/models/imported/chain_strap_high_heels.glb",
    "category": "heels",
    "displayName": "Chain Strap High Heels",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": true,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_2": {
        "label": "Silver",
        "identifyBy": "material",
        "matchNames": [
          "silver"
        ],
        "default": "#FFFFFF"
      },
      "sole": {
        "label": "Sole",
        "identifyBy": "material",
        "matchNames": [
          "sole"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": true,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "soleAxis": "z",
    "heelDirection": 1,
    "defaultMaterial": "leather"
  },
  "imported-curvy_sandal_high_heels": {
    "modelPath": "/static/models/imported/curvy_sandal_high_heels.glb",
    "category": "heels",
    "displayName": "Curvy Sandal High Heels",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": true,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_1": {
        "label": "Black",
        "identifyBy": "material",
        "matchNames": [
          "black"
        ],
        "default": "#241E0E"
      },
      "part_3": {
        "label": "Top Piece",
        "identifyBy": "material",
        "matchNames": [
          "top_piece"
        ],
        "default": "#171717"
      },
      "part_4": {
        "label": "Insole",
        "identifyBy": "material",
        "matchNames": [
          "insole"
        ],
        "default": "#1B1B1B"
      },
      "sole": {
        "label": "Outsole",
        "identifyBy": "material",
        "matchNames": [
          "outsole"
        ],
        "default": "#E71816"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": true,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "soleAxis": "z",
    "heelDirection": 1,
    "defaultMaterial": "leather"
  },
  "imported-duinn_shoes_womens_hiking_sandal_sport": {
    "modelPath": "/static/models/imported/duinn_shoes_womens_hiking_sandal_sport.glb",
    "category": "sandals",
    "displayName": "Duinn Shoes Womens Hiking Sandal Sport",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": true,
    "components": {
      "part_1": {
        "label": "Asset Mat Mr",
        "identifyBy": "material",
        "matchNames": [
          "ASSET_MAT_MR"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "synthetic"
  },
  "imported-free_shoe_model": {
    "modelPath": "/static/models/imported/free_shoe_model.glb",
    "category": "sneakers",
    "displayName": "Free Shoe Model",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": true,
    "components": {
      "part_1": {
        "label": "Model",
        "identifyBy": "material",
        "matchNames": [
          "model"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "mesh"
  },
  "imported-leather_jewel": {
    "modelPath": "/static/models/imported/leather_jewel.glb",
    "category": "formal",
    "displayName": "Leather Jewel",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_1": {
        "label": "Material 001",
        "identifyBy": "material",
        "matchNames": [
          "Material.001"
        ],
        "default": "#FFFFFF"
      },
      "part_2": {
        "label": "Grill",
        "identifyBy": "material",
        "matchNames": [
          "Grill"
        ],
        "default": "#000000"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "leather"
  },
  "imported-leather_shoes": {
    "modelPath": "/static/models/imported/leather_shoes.glb",
    "category": "formal",
    "displayName": "Leather Shoes",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": true,
    "components": {
      "part_1": {
        "label": "Rootnode",
        "identifyBy": "material",
        "matchNames": [
          "RootNode"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "leather"
  },
  "imported-nike_east_k_75_low_poly_freebie": {
    "modelPath": "/static/models/imported/nike_east_k_75_low_poly_freebie.glb",
    "category": "sneakers",
    "displayName": "Nike East K 75 Low Poly Freebie",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_1": {
        "label": "Lace",
        "identifyBy": "material",
        "matchNames": [
          "Lace"
        ],
        "default": "#FFFFFF"
      },
      "part_2": {
        "label": "Plastic",
        "identifyBy": "material",
        "matchNames": [
          "plastic"
        ],
        "default": "#FFFFFF"
      },
      "part_3": {
        "label": "Left",
        "identifyBy": "material",
        "matchNames": [
          "Left"
        ],
        "default": "#FFFFFF"
      },
      "part_4": {
        "label": "Right",
        "identifyBy": "material",
        "matchNames": [
          "Right"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "mesh"
  },
  "imported-skechers_shoe": {
    "modelPath": "/static/models/imported/skechers_shoe.glb",
    "category": "sneakers",
    "displayName": "Skechers Shoe",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_1": {
        "label": "Lambert3Sg",
        "identifyBy": "material",
        "matchNames": [
          "lambert3SG"
        ],
        "default": "#FFFFFF"
      },
      "part_2": {
        "label": "Lambert4Sg",
        "identifyBy": "material",
        "matchNames": [
          "lambert4SG"
        ],
        "default": "#FFFFFF"
      },
      "part_3": {
        "label": "Lambert2Sg",
        "identifyBy": "material",
        "matchNames": [
          "lambert2SG"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "mesh"
  },
  "imported-sneaker_b33": {
    "modelPath": "/static/models/imported/sneaker_b33.glb",
    "category": "sneakers",
    "displayName": "Sneaker B33",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": true,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_1": {
        "label": "Decal 001",
        "identifyBy": "material",
        "matchNames": [
          "Decal.001"
        ],
        "default": "#FFFFFF"
      },
      "part_2": {
        "label": "Decal Pattern",
        "identifyBy": "material",
        "matchNames": [
          "Decal_Pattern"
        ],
        "default": "#FFFFFF"
      },
      "part_3": {
        "label": "Fabric 001",
        "identifyBy": "material",
        "matchNames": [
          "Fabric.001"
        ],
        "default": "#FFFFFF"
      },
      "part_4": {
        "label": "Fabric Pattern",
        "identifyBy": "material",
        "matchNames": [
          "Fabric_Pattern"
        ],
        "default": "#FFFFFF"
      },
      "part_5": {
        "label": "Leather 001",
        "identifyBy": "material",
        "matchNames": [
          "Leather.001"
        ],
        "default": "#FFFFFF"
      },
      "part_7": {
        "label": "Stitches Grey",
        "identifyBy": "material",
        "matchNames": [
          "Stitches_Grey"
        ],
        "default": "#FFFFFF"
      },
      "part_8": {
        "label": "Stitches Trio",
        "identifyBy": "material",
        "matchNames": [
          "Stitches_Trio"
        ],
        "default": "#FFFFFF"
      },
      "part_9": {
        "label": "Stitches V 002",
        "identifyBy": "material",
        "matchNames": [
          "Stitches_V.002"
        ],
        "default": "#FFFFFF"
      },
      "part_10": {
        "label": "Stitches White",
        "identifyBy": "material",
        "matchNames": [
          "Stitches_White"
        ],
        "default": "#FFFFFF"
      },
      "sole": {
        "label": "Outsole / Rubber",
        "identifyBy": "material",
        "matchNames": [
          "Rubber"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": true,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "soleAxis": "x",
    "heelDirection": 1,
    "defaultMaterial": "mesh"
  },
  "imported-used_canguro_shoes_____free": {
    "modelPath": "/static/models/imported/used_canguro_shoes_____free.glb",
    "category": "casual",
    "displayName": "Used Canguro Shoes     Free",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": true,
    "components": {
      "part_1": {
        "label": "Canguro",
        "identifyBy": "material",
        "matchNames": [
          "canguro"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "canvas"
  },
  "imported-ysl_high_heels": {
    "modelPath": "/static/models/imported/ysl_high_heels.glb",
    "category": "heels",
    "displayName": "Ysl High Heels",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": true,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_1": {
        "label": "Base",
        "identifyBy": "material",
        "matchNames": [
          "base"
        ],
        "default": "#FFFFFF"
      },
      "part_2": {
        "label": "Black Metal",
        "identifyBy": "material",
        "matchNames": [
          "black_metal"
        ],
        "default": "#090909"
      },
      "part_4": {
        "label": "Material 001",
        "identifyBy": "material",
        "matchNames": [
          "Material.001"
        ],
        "default": "#F4C977"
      },
      "part_5": {
        "label": "Toppiece",
        "identifyBy": "material",
        "matchNames": [
          "topPiece"
        ],
        "default": "#171717"
      },
      "sole": {
        "label": "Sole",
        "identifyBy": "material",
        "matchNames": [
          "sole"
        ],
        "default": "#141414"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": true,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "soleAxis": "z",
    "heelDirection": 1,
    "defaultMaterial": "leather"
  },
  "imported-zapato_de_salon_slingback": {
    "modelPath": "/static/models/imported/zapato_de_salon_slingback.glb",
    "category": "heels",
    "displayName": "Zapato De Salon Slingback",
    "draco": false,
    "cameraPos": [
      3,
      2,
      5
    ],
    "cameraTarget": [
      0,
      0,
      0
    ],
    "supportsSoleProfile": false,
    "supportsSurfaceMaterial": true,
    "singleSurface": false,
    "components": {
      "part_1": {
        "label": "Base Mat 006",
        "identifyBy": "material",
        "matchNames": [
          "base_mat.006"
        ],
        "default": "#FFFFFF"
      },
      "part_2": {
        "label": "Leather Mat 001",
        "identifyBy": "material",
        "matchNames": [
          "leather_mat.001"
        ],
        "default": "#FFFFFF"
      },
      "part_3": {
        "label": "Line Mat 002",
        "identifyBy": "material",
        "matchNames": [
          "line_mat.002"
        ],
        "default": "#FFFFFF"
      },
      "part_4": {
        "label": "Metal Mat 001",
        "identifyBy": "material",
        "matchNames": [
          "metal_mat.001"
        ],
        "default": "#E2A059"
      },
      "part_5": {
        "label": "Stitches Mat 006",
        "identifyBy": "material",
        "matchNames": [
          "Stitches_mat.006"
        ],
        "default": "#FFFFFF"
      },
      "part_6": {
        "label": "Stitches1 Mat 001",
        "identifyBy": "material",
        "matchNames": [
          "Stitches1_mat.001"
        ],
        "default": "#FFFFFF"
      }
    },
    "legacyMap": {},
    "capabilities": {
      "componentColors": true,
      "surfaceMaterials": true,
      "soleProfile": false,
      "decorations": true
    },
    "notes": "Color controls target the original GLB material groups. Surface finishes use the shared PBR roughness/texture profiles. Sole profiles are enabled only when a separate outsole material mesh is present.",
    "defaultMaterial": "leather"
  },
  "urban-runner": "vayelle-runner",
  "retro-flex": "vayelle-runner",
  "mono-classic": "cloud-street"
};

/**
 * Resolve a shoe_id to its config object (follows alias chains).
 * Returns null if not found.
 */
function vayelleGetConfig(shoeId) {
  if (!shoeId) return null;
  var cfg = VAYELLE_SHOE_CONFIGS[shoeId];
  if (!cfg) return null;
  if (typeof cfg === 'string') cfg = VAYELLE_SHOE_CONFIGS[cfg];
  if (!cfg || typeof cfg !== 'object') return null;
  return cfg;
}

/**
 * Map a legacy studio color key (upper, sole, laces, toe, heel, stripe)
 * to the config's component key. Returns the original key if no mapping.
 */
function vayelleMapLegacyKey(cfg, legacyKey) {
  if (cfg && cfg.legacyMap && cfg.legacyMap[legacyKey]) {
    return cfg.legacyMap[legacyKey];
  }
  return legacyKey;
}
