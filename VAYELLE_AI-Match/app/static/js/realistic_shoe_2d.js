/**
 * VAYELLE Realistic 2D Footwear Customizer Engine
 * Product-specific, component-mask-based realistic shoe renderer.
 * Supports:
 *   - 'runner' (VAYELLE Runner / ctar0403_shoe.glb): 7 components
 *   - 'street' (Cloud Street / natali_pp_model.glb): 8 components
 *   - 'heel'   (VAYELLE Heel / clover_heel.glb): 4 components (heel stem fused into body)
 *   - 'generic' (legacy fallback sneaker silhouette)
 */

(function (root, factory) {
  if (typeof define === 'function' && define.amd) {
    define([], factory);
  } else if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.Vayelle2D = factory();
  }
}(typeof self !== 'undefined' ? self : this, function () {

  // Material surface characteristics (visual 2D canvas simulation)
  const MATERIALS = {
    leather: {
      name: 'Leather',
      roughness: 0.35,
      specular: 0.45,
      texture: 'leather',
      drawTexture: function(ctx, w, h) {
        ctx.save();
        // Smooth full-grain sheen + subtle natural creases
        const sheen = ctx.createLinearGradient(110, 95, 360, 235);
        sheen.addColorStop(0, 'rgba(255,255,255,0.22)');
        sheen.addColorStop(0.35, 'rgba(255,255,255,0.06)');
        sheen.addColorStop(1, 'rgba(0,0,0,0.08)');
        ctx.fillStyle = sheen;
        ctx.fillRect(0, 0, w, h);
        ctx.strokeStyle = 'rgba(0,0,0,0.07)';
        ctx.lineWidth = 0.6;
        for (let i = 0; i < 48; i++) {
          const x = 80 + (i * 19) % (w - 160);
          const y = 95 + (i * 23) % (h - 170);
          ctx.beginPath();
          ctx.moveTo(x, y);
          ctx.bezierCurveTo(x + 4, y - 2, x + 8, y + 2, x + 12, y);
          ctx.stroke();
        }
        ctx.restore();
      }
    },
    suede: {
      name: 'Suede',
      roughness: 0.90,
      specular: 0.10,
      texture: 'suede',
      drawTexture: function(ctx, w, h) {
        ctx.save();
        // Soft matte velvet nap
        ctx.fillStyle = 'rgba(0,0,0,0.08)';
        for (let i = 0; i < 420; i++) {
          const x = 75 + (i * 29) % (w - 140);
          const y = 90 + (i * 41) % (h - 160);
          ctx.fillRect(x, y, 1.4, 1.4);
        }
        ctx.fillStyle = 'rgba(255,255,255,0.05)';
        for (let i = 0; i < 220; i++) {
          const x = 80 + (i * 31) % (w - 150);
          const y = 95 + (i * 37) % (h - 165);
          ctx.fillRect(x, y, 1.2, 1.2);
        }
        ctx.restore();
      }
    },
    mesh: {
      name: 'Mesh',
      roughness: 0.65,
      specular: 0.25,
      texture: 'mesh',
      drawTexture: function(ctx, w, h) {
        ctx.save();
        ctx.fillStyle = 'rgba(0,0,0,0.12)';
        for (let x = 85; x < w - 70; x += 6) {
          for (let y = 95; y < h - 85; y += 6) {
            ctx.beginPath();
            ctx.arc(x + (y % 12 === 0 ? 3 : 0), y, 1.25, 0, Math.PI * 2);
            ctx.fill();
          }
        }
        ctx.restore();
      }
    },
    canvas: {
      name: 'Canvas',
      roughness: 0.85,
      specular: 0.15,
      texture: 'canvas',
      drawTexture: function(ctx, w, h) {
        ctx.save();
        ctx.strokeStyle = 'rgba(0,0,0,0.09)';
        ctx.lineWidth = 0.65;
        for (let i = 60; i < w - 40; i += 4.5) {
          ctx.beginPath(); ctx.moveTo(i, 85); ctx.lineTo(i + 18, h - 75); ctx.stroke();
          ctx.beginPath(); ctx.moveTo(i + 18, 85); ctx.lineTo(i, h - 75); ctx.stroke();
        }
        ctx.restore();
      }
    },
    synthetic: {
      name: 'Synthetic',
      roughness: 0.20,
      specular: 0.60,
      texture: 'synthetic',
      drawTexture: function(ctx, w, h) {
        ctx.save();
        const grad = ctx.createLinearGradient(110, 85, 420, 240);
        grad.addColorStop(0, 'rgba(255,255,255,0.34)');
        grad.addColorStop(0.28, 'rgba(255,255,255,0.04)');
        grad.addColorStop(0.6, 'rgba(255,255,255,0.16)');
        grad.addColorStop(1, 'rgba(0,0,0,0.18)');
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, w, h);
        ctx.restore();
      }
    }
  };

  function hexToRgb(hex) {
    let clean = (hex || '#000000').replace('#', '').trim();
    if (clean.length === 3) clean = clean.split('').map(c => c + c).join('');
    const num = parseInt(clean, 16) || 0;
    return { r: (num >> 16) & 255, g: (num >> 8) & 255, b: num & 255 };
  }

  function adjustBrightness(hex, percent) {
    const { r, g, b } = hexToRgb(hex);
    const amt = Math.round(2.55 * percent);
    const nr = Math.min(255, Math.max(0, r + amt));
    const ng = Math.min(255, Math.max(0, g + amt));
    const nb = Math.min(255, Math.max(0, b + amt));
    return `rgb(${nr},${ng},${nb})`;
  }

  function resolveSilhouette(options) {
    if (options.silhouette) return options.silhouette;
    const sid = String(options.shoeId || '').trim().toLowerCase();
    if (sid === 'vayelle-heel' || sid === 'daily-canvas') return 'heel';
    if (sid === 'cloud-street' || sid === 'mono-classic') return 'street';
    if (sid === 'vayelle-runner' || sid === 'urban-runner' || sid === 'retro-flex') return 'runner';
    return 'generic';
  }

  function drawShadow(ctx, w, h, cx, cy, rx) {
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx, 14, 0, 0, Math.PI * 2);
    const shadowGrad = ctx.createRadialGradient(cx, cy, 10, cx, cy, rx);
    shadowGrad.addColorStop(0, 'rgba(0, 0, 0, 0.36)');
    shadowGrad.addColorStop(0.5, 'rgba(0, 0, 0, 0.12)');
    shadowGrad.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = shadowGrad;
    ctx.fill();
    ctx.restore();
  }

  function getSoleMetrics(soleStyle) {
    let soleHeight = 34, soleOffsetY = 0, heelLift = 0, hasLugs = false, isPlatform = false;
    if (soleStyle === 'platform') { soleHeight = 52; soleOffsetY = -12; isPlatform = true; }
    else if (soleStyle === 'chunky') { soleHeight = 56; soleOffsetY = -14; hasLugs = true; }
    else if (soleStyle === 'runner') { soleHeight = 42; soleOffsetY = -6; heelLift = 8; }
    else if (soleStyle === 'wedge') { soleHeight = 50; soleOffsetY = -10; heelLift = 18; }
    return { soleHeight, soleOffsetY, heelLift, hasLugs, isPlatform };
  }

  /**
   * Draw realistic lugged tread teeth along bottom of chunky sole
   */
  function drawLugTread(ctx, startX, endX, bottomY, color) {
    ctx.save();
    ctx.fillStyle = adjustBrightness(color, -35);
    for (let x = startX; x < endX - 16; x += 22) {
      ctx.beginPath();
      ctx.moveTo(x, bottomY - 2);
      ctx.lineTo(x + 14, bottomY - 2);
      ctx.lineTo(x + 11, bottomY + 6);
      ctx.lineTo(x + 3, bottomY + 6);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
  }

  /**
   * 1. VAYELLE Runner (ctar0403_shoe.glb) — 7 components:
   *    Main_Body (Upper), Sole, Laces, Flap (Tongue), Tag, Insole, Main_Shoe_Inside (Lining)
   */
  function renderRunner(ctx, w, h, comp, legacy, material, soleStyle) {
    const c = {
      upper:  comp.Main_Body        || legacy.upper || '#E55B3C',
      sole:   comp.Sole             || legacy.sole  || '#1A1A1A',
      laces:  comp.Laces            || legacy.laces || '#FFFFFF',
      tongue: comp.Flap             || legacy.toe   || '#E55B3C',
      tag:    comp.Tag              || legacy.stripe|| '#CCCCCC',
      insole: comp.Insole           || '#FFFFFF',
      lining: comp.Main_Shoe_Inside || legacy.heel  || '#FFFFFF',
      eyelets: comp.Rings            || '#D1D5DB',
      laceHardware: comp.Hook        || '#B9B9B9',
      stitching: comp.Stitches       || adjustBrightness(comp.Main_Body || legacy.upper || '#E55B3C', -28),
    };
    const { soleHeight, soleOffsetY, heelLift, hasLugs, isPlatform } = getSoleMetrics(soleStyle);
    const soleTopY = 236 + soleOffsetY;
    const soleBottomY = soleTopY + soleHeight;
    const heelTopY = soleTopY - heelLift * 0.35;
    const heelBottomY = soleBottomY + heelLift * 0.25;

    drawShadow(ctx, w, h, w / 2 + 6, soleBottomY + (hasLugs ? 10 : 6), 212);

    // 1. Layered Cupsole (Sole)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(80, heelTopY);
    ctx.bezierCurveTo(155, soleTopY + 3, 280, soleTopY + 2, 395, soleTopY - 6);
    ctx.bezierCurveTo(445, soleTopY - 10, 478, soleTopY - 18, 494, soleTopY - 22);
    // Toe bumper curve
    ctx.bezierCurveTo(506, soleTopY - 16, 508, soleTopY + 8, 496, soleBottomY - 6);
    // Outsole bottom profile with subtle arch curve
    ctx.bezierCurveTo(430, soleBottomY, 345, soleBottomY - 2, 265, soleBottomY - 6);
    ctx.bezierCurveTo(195, soleBottomY - 8, 130, heelBottomY, 82, heelBottomY);
    ctx.bezierCurveTo(72, heelBottomY - 10, 72, heelTopY + 8, 80, heelTopY);
    ctx.closePath();
    ctx.clip();

    ctx.fillStyle = c.sole;
    ctx.fillRect(0, 0, w, h);

    // 3D Cupsole vertical volume gradient
    const soleGrad = ctx.createLinearGradient(0, soleTopY - 10, 0, soleBottomY + 4);
    soleGrad.addColorStop(0, 'rgba(255,255,255,0.28)');
    soleGrad.addColorStop(0.22, 'rgba(255,255,255,0.06)');
    soleGrad.addColorStop(0.7, 'rgba(0,0,0,0.05)');
    soleGrad.addColorStop(1, 'rgba(0,0,0,0.45)');
    ctx.fillStyle = soleGrad;
    ctx.fillRect(0, 0, w, h);

    // Midsole Air/stitch channel
    ctx.strokeStyle = 'rgba(255,255,255,0.22)';
    ctx.lineWidth = 1.2;
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    ctx.moveTo(84, heelTopY + 7);
    ctx.bezierCurveTo(185, soleTopY + 9, 345, soleTopY + 5, 492, soleTopY - 12);
    ctx.stroke();
    ctx.setLineDash([]);

    // Platform tier line if platform
    if (isPlatform) {
      ctx.strokeStyle = 'rgba(0,0,0,0.32)';
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(78, soleTopY + 24);
      ctx.lineTo(498, soleTopY + 14);
      ctx.stroke();
    }

    // Outsole rubber tread band
    ctx.fillStyle = 'rgba(0,0,0,0.32)';
    ctx.fillRect(72, soleBottomY - 7, 435, 10);
    ctx.restore();

    if (hasLugs) {
      drawLugTread(ctx, 88, 484, soleBottomY - 1, c.sole);
    }

    // 2. Lining (Main_Shoe_Inside — back collar interior)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(148, 128);
    ctx.bezierCurveTo(175, 104, 224, 102, 248, 118);
    ctx.bezierCurveTo(234, 144, 195, 152, 154, 144);
    ctx.closePath();
    ctx.clip();
    ctx.fillStyle = c.lining;
    ctx.fillRect(0, 0, w, h);
    const linGrad = ctx.createLinearGradient(150, 104, 240, 148);
    linGrad.addColorStop(0, 'rgba(0,0,0,0.42)');
    linGrad.addColorStop(1, 'rgba(255,255,255,0.10)');
    ctx.fillStyle = linGrad;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();

    // 3. Insole (Visible footbed inside collar)
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(196, 134, 30, 8, -0.15, 0, Math.PI * 2);
    ctx.fillStyle = c.insole;
    ctx.fill();
    ctx.strokeStyle = 'rgba(0,0,0,0.22)';
    ctx.lineWidth = 0.8;
    ctx.stroke();
    ctx.restore();

    // 4. Main Body (Upper: Heel Counter + Quarter + Eyestay + Vamp + Toe Box)
    ctx.save();
    ctx.beginPath();
    // Sole seam from heel to toe
    ctx.moveTo(86, heelTopY);
    ctx.bezierCurveTo(160, soleTopY + 3, 285, soleTopY + 1, 395, soleTopY - 6);
    ctx.bezierCurveTo(445, soleTopY - 10, 478, soleTopY - 18, 492, soleTopY - 22);
    // Sculpted toe box curve (low-top court sneaker profile)
    ctx.bezierCurveTo(500, soleTopY - 46, 480, 174, 434, 166);
    ctx.bezierCurveTo(395, 158, 362, 154, 336, 142);
    // Eyestay throat rising to collar
    ctx.bezierCurveTo(306, 126, 278, 108, 250, 102);
    // Collar dip around ankle
    ctx.bezierCurveTo(232, 114, 212, 128, 184, 128);
    ctx.bezierCurveTo(162, 128, 145, 118, 134, 112);
    // Achilles heel curve down to sole
    ctx.bezierCurveTo(116, 128, 98, 154, 90, 188);
    ctx.bezierCurveTo(85, 208, 84, 224, 86, heelTopY);
    ctx.closePath();
    ctx.clip();

    ctx.fillStyle = c.upper;
    ctx.fillRect(0, 0, w, h);

    // Anatomical 3D volume shading
    const uGrad = ctx.createLinearGradient(110, 100, 410, soleTopY);
    uGrad.addColorStop(0, 'rgba(255,255,255,0.34)');
    uGrad.addColorStop(0.42, 'rgba(255,255,255,0.04)');
    uGrad.addColorStop(0.82, 'rgba(0,0,0,0.16)');
    uGrad.addColorStop(1, 'rgba(0,0,0,0.36)');
    ctx.fillStyle = uGrad;
    ctx.fillRect(0, 0, w, h);

    // Material texture
    material.drawTexture(ctx, w, h);

    // Multi-panel sneaker overlays (subtle tonal contrast + double-needle stitching)
    ctx.strokeStyle = c.stitching;
    ctx.lineWidth = 1.1;
    ctx.setLineDash([3, 2.5]);
    // Heel foxing panel seam
    ctx.beginPath();
    ctx.moveTo(148, soleTopY);
    ctx.bezierCurveTo(146, 196, 148, 156, 164, 128);
    ctx.stroke();
    // Quarter mid-panel seam
    ctx.beginPath();
    ctx.moveTo(228, soleTopY);
    ctx.bezierCurveTo(234, 188, 246, 156, 266, 132);
    ctx.stroke();
    // Mudguard / toe-cap overlay seam
    ctx.beginPath();
    ctx.moveTo(356, 152);
    ctx.bezierCurveTo(372, 174, 382, 200, 384, soleTopY - 6);
    ctx.stroke();
    ctx.setLineDash([]);

    // Perforated toe-box ventilation dots
    ctx.fillStyle = 'rgba(0,0,0,0.28)';
    for (let row = 0; row < 3; row++) {
      for (let col = 0; col < 5 - row; col++) {
        const px = 392 + col * 14 + row * 7;
        const py = 166 + row * 9;
        ctx.beginPath();
        ctx.arc(px, py, 1.35, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Subtle sculpted side panel shadow/swoosh contour
    ctx.strokeStyle = adjustBrightness(c.upper, -18);
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    ctx.moveTo(154, 190);
    ctx.bezierCurveTo(215, 208, 290, 204, 362, 170);
    ctx.stroke();
    ctx.restore();

    // 5. Tongue (Flap)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(234, 114);
    ctx.bezierCurveTo(240, 84, 266, 78, 284, 92);
    ctx.bezierCurveTo(294, 108, 304, 126, 316, 138);
    ctx.lineTo(252, 126);
    ctx.closePath();
    ctx.clip();
    ctx.fillStyle = c.tongue;
    ctx.fillRect(0, 0, w, h);
    const tGrad = ctx.createLinearGradient(234, 80, 300, 138);
    tGrad.addColorStop(0, 'rgba(255,255,255,0.34)');
    tGrad.addColorStop(1, 'rgba(0,0,0,0.22)');
    ctx.fillStyle = tGrad;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();

    // 6. Tag (Tongue Woven Label + Heel Tab)
    ctx.save();
    ctx.fillStyle = c.tag;
    ctx.strokeStyle = 'rgba(0,0,0,0.28)';
    ctx.lineWidth = 0.9;
    // Tongue woven badge
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(250, 90, 26, 13, 3); else ctx.rect(250, 90, 26, 13);
    ctx.fill();
    ctx.stroke();
    // Heel pull/brand tab
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(108, 122, 26, 14, 3); else ctx.rect(108, 122, 26, 14);
    ctx.fill();
    ctx.stroke();
    ctx.restore();

    // 7. Laces + Metallic Eyelets (6 crisp lace bars)
    ctx.save();
    const laceSteps = [
      { x1: 248, y1: 108, x2: 270, y2: 120 },
      { x1: 266, y1: 117, x2: 290, y2: 130 },
      { x1: 286, y1: 126, x2: 312, y2: 139 },
      { x1: 306, y1: 136, x2: 332, y2: 148 },
      { x1: 326, y1: 145, x2: 352, y2: 156 },
      { x1: 344, y1: 153, x2: 368, y2: 162 }
    ];
    laceSteps.forEach(lace => {
      ctx.strokeStyle = 'rgba(0,0,0,0.32)';
      ctx.lineWidth = 5.0;
      ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(lace.x1 + 1, lace.y1 + 2); ctx.lineTo(lace.x2 + 1, lace.y2 + 2); ctx.stroke();

      ctx.strokeStyle = c.laces;
      ctx.lineWidth = 4.2;
      ctx.beginPath(); ctx.moveTo(lace.x1, lace.y1); ctx.lineTo(lace.x2, lace.y2); ctx.stroke();

      ctx.strokeStyle = 'rgba(255,255,255,0.45)';
      ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(lace.x1, lace.y1 - 0.8); ctx.lineTo(lace.x2, lace.y2 - 0.8); ctx.stroke();

      [ { x: lace.x1, y: lace.y1 }, { x: lace.x2, y: lace.y2 } ].forEach(eye => {
        ctx.beginPath();
        ctx.arc(eye.x, eye.y, 2.4, 0, Math.PI * 2);
        ctx.fillStyle = c.eyelets;
        ctx.fill();
        ctx.strokeStyle = adjustBrightness(c.eyelets, -25);
        ctx.lineWidth = 0.6;
        ctx.stroke();
      });
    });
    // Small lace-lock / hook accent. The matching Hook mesh is independently
    // color-editable in the Atelier GLB; this draws the corresponding 2D detail.
    if (comp.Hook) {
      ctx.save();
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(302, 130, 14, 10, 2); else ctx.rect(302, 130, 14, 10);
      ctx.fillStyle = c.laceHardware;
      ctx.fill();
      ctx.strokeStyle = adjustBrightness(c.laceHardware, -30);
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(309, 135, 2.1, 0, Math.PI * 2);
      ctx.fillStyle = adjustBrightness(c.laceHardware, -25);
      ctx.fill();
      ctx.restore();
    }
    ctx.restore();
  }

  /**
   * 2. Cloud Street (natali_pp_model.glb) — 8 components:
   *    mesh (Upper), sole, laces, caps (Toe Caps), inner (Lining), stripes, band (Collar Band), patch (Heel Patch)
   */
  function renderStreet(ctx, w, h, comp, legacy, material, soleStyle) {
    const c = {
      upper:   comp.mesh    || legacy.upper  || '#FFFFFF',
      sole:    comp.sole    || legacy.sole   || '#1A1A1A',
      laces:   comp.laces   || legacy.laces  || '#FFFFFF',
      caps:    comp.caps    || legacy.toe    || '#CCCCCC',
      inner:   comp.inner   || legacy.heel   || '#FFFFFF',
      stripes: comp.stripes || legacy.stripe || '#E55B3C',
      band:    comp.band    || '#1A1A1A',
      patch:   comp.patch   || '#CCCCCC',
    };
    const { soleHeight, soleOffsetY, heelLift, hasLugs, isPlatform } = getSoleMetrics(soleStyle);
    const soleTopY = 236 + soleOffsetY;
    const soleBottomY = soleTopY + soleHeight + 2;
    const heelTopY = soleTopY - heelLift * 0.3;
    const heelBottomY = soleBottomY + heelLift * 0.25;

    drawShadow(ctx, w, h, w / 2 + 5, soleBottomY + (hasLugs ? 10 : 6), 205);

    // 1. Vulcanized / Skate Street Sole (sole)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(86, heelTopY);
    ctx.lineTo(486, soleTopY - 6);
    ctx.bezierCurveTo(498, soleTopY - 2, 500, soleBottomY - 6, 486, soleBottomY);
    ctx.bezierCurveTo(360, soleBottomY + 1, 210, heelBottomY, 86, heelBottomY);
    ctx.bezierCurveTo(74, heelBottomY - 6, 76, heelTopY + 4, 86, heelTopY);
    ctx.closePath();
    ctx.clip();
    ctx.fillStyle = c.sole;
    ctx.fillRect(0, 0, w, h);
    const sGrad = ctx.createLinearGradient(0, soleTopY, 0, soleBottomY);
    sGrad.addColorStop(0, 'rgba(255,255,255,0.26)');
    sGrad.addColorStop(0.55, 'rgba(0,0,0,0.05)');
    sGrad.addColorStop(1, 'rgba(0,0,0,0.44)');
    ctx.fillStyle = sGrad;
    ctx.fillRect(0, 0, w, h);
    // Foxing tape pinstripe
    ctx.fillStyle = 'rgba(255,255,255,0.22)';
    ctx.fillRect(84, soleTopY + 4, 408, 2.5);
    if (isPlatform) {
      ctx.strokeStyle = 'rgba(0,0,0,0.34)';
      ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(80, soleTopY + 24); ctx.lineTo(492, soleTopY + 20); ctx.stroke();
    }
    // Ribbed vulcanized toe bumper lines
    ctx.strokeStyle = 'rgba(0,0,0,0.22)';
    ctx.lineWidth = 1;
    for (let tx = 448; tx < 490; tx += 5) {
      ctx.beginPath(); ctx.moveTo(tx, soleTopY - 3); ctx.lineTo(tx, soleBottomY - 2); ctx.stroke();
    }
    ctx.restore();

    if (hasLugs) {
      drawLugTread(ctx, 92, 480, soleBottomY - 1, c.sole);
    }

    // 2. Inner Lining (inner)
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(186, 126, 40, 14, -0.15, 0, Math.PI * 2);
    ctx.fillStyle = c.inner;
    ctx.fill();
    ctx.strokeStyle = 'rgba(0,0,0,0.25)';
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.restore();

    // 3. Upper (mesh)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(94, heelTopY);
    ctx.lineTo(476, soleTopY - 6);
    ctx.bezierCurveTo(486, 200, 456, 174, 392, 164);
    ctx.bezierCurveTo(348, 148, 298, 122, 248, 112);
    ctx.bezierCurveTo(210, 106, 165, 114, 132, 132);
    ctx.bezierCurveTo(104, 152, 94, 195, 94, heelTopY);
    ctx.closePath();
    ctx.clip();
    ctx.fillStyle = c.upper;
    ctx.fillRect(0, 0, w, h);
    const uGrad = ctx.createLinearGradient(120, 108, 360, soleTopY);
    uGrad.addColorStop(0, 'rgba(255,255,255,0.34)');
    uGrad.addColorStop(0.55, 'rgba(0,0,0,0)');
    uGrad.addColorStop(1, 'rgba(0,0,0,0.30)');
    ctx.fillStyle = uGrad;
    ctx.fillRect(0, 0, w, h);
    material.drawTexture(ctx, w, h);
    // Double-needle quarter stitching
    ctx.strokeStyle = adjustBrightness(c.upper, -26);
    ctx.lineWidth = 1;
    ctx.setLineDash([3, 2.5]);
    ctx.beginPath();
    ctx.moveTo(160, soleTopY);
    ctx.bezierCurveTo(158, 188, 164, 156, 184, 134);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();

    // 4. Toe Caps (caps)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(380, soleTopY - 5);
    ctx.lineTo(482, soleTopY - 6);
    ctx.bezierCurveTo(494, 200, 466, 172, 404, 165);
    ctx.bezierCurveTo(384, 174, 378, 208, 380, soleTopY - 5);
    ctx.closePath();
    ctx.clip();
    ctx.fillStyle = c.caps;
    ctx.fillRect(0, 0, w, h);
    const capGrad = ctx.createRadialGradient(450, 190, 10, 450, 190, 80);
    capGrad.addColorStop(0, 'rgba(255,255,255,0.35)');
    capGrad.addColorStop(1, 'rgba(0,0,0,0.28)');
    ctx.fillStyle = capGrad;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();

    // 5. Heel Patch (patch)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(94, heelTopY);
    ctx.lineTo(152, soleTopY);
    ctx.bezierCurveTo(148, 194, 146, 158, 152, 134);
    ctx.bezierCurveTo(124, 144, 102, 168, 94, heelTopY);
    ctx.closePath();
    ctx.clip();
    ctx.fillStyle = c.patch;
    ctx.fillRect(0, 0, w, h);
    const pGrad = ctx.createLinearGradient(94, 140, 152, soleTopY);
    pGrad.addColorStop(0, 'rgba(255,255,255,0.25)');
    pGrad.addColorStop(1, 'rgba(0,0,0,0.28)');
    ctx.fillStyle = pGrad;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();

    // 6. Collar Band (band)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(132, 132);
    ctx.bezierCurveTo(166, 112, 212, 106, 248, 114);
    ctx.lineTo(234, 134);
    ctx.bezierCurveTo(198, 128, 164, 134, 142, 150);
    ctx.closePath();
    ctx.fillStyle = c.band;
    ctx.fill();
    ctx.restore();

    // 7. Twin/Triple Street Stripes (stripes)
    ctx.save();
    ctx.fillStyle = c.stripes;
    [0, 20, 40].forEach(dx => {
      ctx.beginPath();
      ctx.moveTo(224 + dx, 156);
      ctx.lineTo(238 + dx, 156);
      ctx.lineTo(208 + dx, soleTopY - 4);
      ctx.lineTo(194 + dx, soleTopY - 4);
      ctx.closePath();
      ctx.fill();
    });
    ctx.restore();

    // 8. Laces + Eyelets
    ctx.save();
    const laceSteps = [
      { x1: 248, y1: 118, x2: 270, y2: 130 },
      { x1: 272, y1: 128, x2: 296, y2: 140 },
      { x1: 296, y1: 138, x2: 322, y2: 151 },
      { x1: 322, y1: 149, x2: 348, y2: 161 },
      { x1: 346, y1: 159, x2: 372, y2: 168 }
    ];
    laceSteps.forEach(lace => {
      ctx.strokeStyle = 'rgba(0,0,0,0.28)';
      ctx.lineWidth = 5;
      ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(lace.x1 + 1, lace.y1 + 2); ctx.lineTo(lace.x2 + 1, lace.y2 + 2); ctx.stroke();
      ctx.strokeStyle = c.laces;
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(lace.x1, lace.y1); ctx.lineTo(lace.x2, lace.y2); ctx.stroke();
      [ { x: lace.x1, y: lace.y1 }, { x: lace.x2, y: lace.y2 } ].forEach(eye => {
        ctx.beginPath(); ctx.arc(eye.x, eye.y, 2.2, 0, Math.PI * 2);
        ctx.fillStyle = '#d1d5db'; ctx.fill();
      });
    });
    ctx.restore();
  }

  /**
   * 3. VAYELLE Heel (clover_heel.glb) — 4 components ONLY:
   *    body (Upper + Heel fused), sole (Outsole), inner_base (Insole), inner_side (Lining)
   */
  function renderHeel(ctx, w, h, comp, legacy, material) {
    const c = {
      body:       comp.body       || legacy.upper || '#8B4E6B',
      sole:       comp.sole       || legacy.sole  || '#1A1A1A',
      inner_base: comp.inner_base || legacy.toe   || '#D4A5B5',
      inner_side: comp.inner_side || legacy.heel  || '#D4A5B5',
    };

    // Two-point contact shadow (heel tip + forefoot ball)
    drawShadow(ctx, w, h, 175, 316, 48);
    drawShadow(ctx, w, h, 385, 316, 105);

    // 1. Inner Lining (inner_side) — visible inside open throat
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(155, 118);
    ctx.bezierCurveTo(190, 175, 255, 232, 345, 246);
    ctx.bezierCurveTo(320, 265, 245, 242, 165, 168);
    ctx.closePath();
    ctx.fillStyle = c.inner_side;
    ctx.fill();
    const sideGrad = ctx.createLinearGradient(160, 120, 320, 250);
    sideGrad.addColorStop(0, 'rgba(0,0,0,0.28)');
    sideGrad.addColorStop(1, 'rgba(255,255,255,0.1)');
    ctx.fillStyle = sideGrad;
    ctx.fill();
    ctx.restore();

    // 2. Insole Footbed (inner_base)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(158, 134);
    ctx.bezierCurveTo(192, 195, 255, 256, 365, 276);
    ctx.lineTo(355, 286);
    ctx.bezierCurveTo(240, 265, 176, 196, 148, 138);
    ctx.closePath();
    ctx.fillStyle = c.inner_base;
    ctx.fill();
    ctx.restore();

    // 3. Upper + Stiletto Heel Stem (body — fused)
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(132, 110);
    ctx.bezierCurveTo(148, 108, 160, 118, 176, 162);
    ctx.bezierCurveTo(205, 222, 268, 256, 346, 254);
    ctx.bezierCurveTo(385, 252, 435, 254, 466, 276);
    ctx.bezierCurveTo(476, 286, 472, 298, 456, 302);
    ctx.bezierCurveTo(395, 308, 330, 306, 280, 282);
    ctx.bezierCurveTo(235, 260, 194, 214, 164, 206);
    ctx.bezierCurveTo(158, 240, 156, 278, 158, 308);
    ctx.lineTo(142, 308);
    ctx.bezierCurveTo(140, 255, 132, 190, 126, 142);
    ctx.bezierCurveTo(124, 122, 126, 112, 132, 110);
    ctx.closePath();
    ctx.clip();

    ctx.fillStyle = c.body;
    ctx.fillRect(0, 0, w, h);

    const bodyGrad = ctx.createLinearGradient(130, 110, 440, 305);
    bodyGrad.addColorStop(0, 'rgba(255,255,255,0.36)');
    bodyGrad.addColorStop(0.45, 'rgba(255,255,255,0.06)');
    bodyGrad.addColorStop(0.85, 'rgba(0,0,0,0.22)');
    bodyGrad.addColorStop(1, 'rgba(0,0,0,0.40)');
    ctx.fillStyle = bodyGrad;
    ctx.fillRect(0, 0, w, h);
    material.drawTexture(ctx, w, h);

    ctx.strokeStyle = 'rgba(255,255,255,0.28)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(132, 130);
    ctx.bezierCurveTo(136, 195, 144, 250, 146, 302);
    ctx.stroke();
    ctx.restore();

    // 4. Outsole (sole) — thin forefoot sole + heel tap
    ctx.save();
    ctx.fillStyle = c.sole;
    ctx.beginPath();
    ctx.moveTo(466, 296);
    ctx.bezierCurveTo(458, 308, 385, 314, 325, 306);
    ctx.bezierCurveTo(275, 294, 230, 260, 166, 212);
    ctx.lineTo(164, 204);
    ctx.bezierCurveTo(232, 250, 278, 286, 328, 298);
    ctx.bezierCurveTo(385, 306, 452, 300, 466, 296);
    ctx.closePath();
    ctx.fill();
    ctx.fillRect(142, 304, 16, 7);
    ctx.restore();
  }

  /**
   * 4. Generic legacy sneaker fallback (when no product-specific config is matched)
   */
  function renderGeneric(ctx, w, h, colors, material, soleStyle) {
    renderRunner(ctx, w, h, {}, colors, material, soleStyle);
  }

  function render(options) {
    const w = options.width || 560;
    const h = options.height || 360;
    const colors = Object.assign({
      upper: '#E55B3C',
      toe: '#FFFFFF',
      heel: '#FFFFFF',
      sole: '#1A1A1A',
      laces: '#FFFFFF',
      stripe: '#000000'
    }, options.colors || {});
    const comp = options.componentColors || {};

    const materialKey = (options.material || 'mesh').toLowerCase();
    const material = MATERIALS[materialKey] || MATERIALS.mesh;
    const soleStyle = (options.soleStyle || options.sole || 'flat').toLowerCase();
    const silhouette = resolveSilhouette(options);

    const canvas = options.targetCanvas || document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, w, h);

    if (silhouette === 'heel') {
      renderHeel(ctx, w, h, comp, colors, material);
    } else if (silhouette === 'street') {
      renderStreet(ctx, w, h, comp, colors, material, soleStyle);
    } else if (silhouette === 'runner') {
      renderRunner(ctx, w, h, comp, colors, material, soleStyle);
    } else {
      renderGeneric(ctx, w, h, colors, material, soleStyle);
    }

    return canvas;
  }

  return {
    render: render,
    MATERIALS: MATERIALS,
    resolveSilhouette: resolveSilhouette
  };
}));
