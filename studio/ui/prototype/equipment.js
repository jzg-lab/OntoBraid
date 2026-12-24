import * as THREE from "../node_modules/three/build/three.module.js";

function texturePlane(parent, canvas, w, h, position, transparent = false) {
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = 4;
  const face = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({
    map, transparent, depthWrite: !transparent, toneMapped: false
  }));
  face.position.set(...position);
  parent.add(face);
  return face;
}

// A blurred footprint leaves the matte floor continuous with the page.
// No opaque base or enclosure underneath the model.
let shadowMask;
function makeShadowMask() {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 384;
  const c = canvas.getContext("2d");
  for (const [blur, dx, dy, alpha] of [[38, 17, -6, .22], [14, 4, 1, .18], [4, 0, 0, .19]]) {
    c.save();
    c.shadowColor = "rgba(80,45,21," + alpha + ")";
    c.shadowBlur = blur;
    c.shadowOffsetX = 512 + dx;
    c.shadowOffsetY = dy;
    c.fillStyle = "#000";
    c.beginPath();
    c.roundRect(96 - 512, 96, 192, 192, 15);
    c.fill();
    c.restore();
  }
  return canvas;
}
export function contactShadow(parent, x, z, w, depth, y = 0) {
  shadowMask ??= makeShadowMask();
  const shadow = texturePlane(parent, shadowMask, w * 2, depth * 2, [x, y, z], true);
  shadow.rotation.x = -Math.PI / 2;
  shadow.userData.shadow = true;
  return shadow;
}

// An original, local screen texture. The linework echoes the globe's wave
// layer without putting customer names, live readings or account data on it.
function desktopArtwork() {
  const canvas = document.createElement("canvas");
  canvas.width = 1080; canvas.height = 675;
  const c = canvas.getContext("2d");
  const wash = c.createLinearGradient(120, -60, 760, 760);
  wash.addColorStop(0, "#262934");
  wash.addColorStop(.32, "#613c38");
  wash.addColorStop(.7, "#df6c31");
  wash.addColorStop(1, "#ffcf90");
  c.fillStyle = wash;
  c.fillRect(0, 0, 1080, 675);
  for (let i = 0; i < 76; i++) {
    const k = i / 75;
    c.beginPath();
    c.moveTo(-20, 185 + 270 * k);
    c.bezierCurveTo(316, 158 + 72 * k, 445, 865 - 300 * k, 775, 395 - 142 * k);
    c.bezierCurveTo(895, 230 - 165 * k, 975, 188 + 75 * k, 1110, 40 + 320 * k);
    c.strokeStyle = "rgba(255,228,174," + (.25 + .55 * k) + ")";
    c.lineWidth = 1.65;
    c.stroke();
  }
  for (let i = 0; i < 38; i++) {
    c.beginPath(); c.moveTo(-8, 370 + 5 * i);
    c.bezierCurveTo(350, 730 - 9 * i, 780, 218 + i * 4, 1090, 300 + 8 * i);
    c.strokeStyle = "#ffeed388"; c.lineWidth = 1.3; c.stroke();
  }
  c.strokeStyle = "#fff4dc"; c.lineWidth = 5; c.lineJoin = c.lineCap = "round";
  c.beginPath();
  c.moveTo(93,85); c.lineTo(132,65); c.lineTo(171,85); c.lineTo(132,105); c.closePath();
  for (const y of [104,123]) { c.moveTo(93,y); c.lineTo(132,y+20); c.lineTo(171,y); }
  c.stroke();
  return canvas;
}
export function display(parent, w, h, position) {
  const artwork = desktopArtwork();
  const canvas = document.createElement("canvas");
  canvas.width = artwork.width;
  canvas.height = artwork.height;
  const c = canvas.getContext("2d");
  const screen = texturePlane(parent, canvas, w, h, position);
  // Mirror the current row with anonymous folder icons. Names, permissions
  // and status remain in the regular, accessible project list.
  screen.name = "display";
  const slot = 110;
  const top = 514, bottom = 634;
  let folders = 0;
  screen.folderAt = uv => {
    if (!folders || !uv) return -1;
    const y = (1 - uv.y) * canvas.height;
    const x = uv.x * canvas.width - (canvas.width - folders * slot) / 2;
    return y >= top && y <= bottom && x >= 0 && x < folders * slot ? Math.floor(x / slot) : -1;
  };
  screen.setFolders = (count, active) => {
    folders = active < 0 ? 0 : count;
    c.drawImage(artwork, 0, 0);
    if (active >= 0) {
      const width = slot * count + 20;
      c.fillStyle = "#3928218c";
      c.beginPath();
      c.roundRect(540 - width / 2, top, width, bottom - top, 37);
      c.fill();
      for (let i = 0; i < count; i++) {
        const x = 540 + (i - (count - 1) / 2) * slot;
        const selected = i === active;
        const y = selected ? 529 : 542;
        c.fillStyle = selected ? "#ff923c" : "#e7b080";
        c.beginPath();
        c.roundRect(x - 37, y, 32, 26, 7);
        c.roundRect(x - 37, y + 8, 74, 49, 7);
        c.fill();
        c.fillStyle = selected ? "#fff7db" : "#ffe7cb";
        c.beginPath();
        c.roundRect(x - 38, y + 16, 76, 44, 8);
        if (selected) c.roundRect(x - 10, 609, 20, 7, 3);
        c.fill();
      }
    }
    screen.material.map.needsUpdate = true;
  };
  screen.setFolders(0, -1);
  return screen;
}

export function notebook(scene, rounded) {
  const base = new THREE.Group();
  base.name = "device";
  scene.add(base);
  const silver = {roughness:.38, metalness:.28};
  const shell = 0xd9d9d7;
  contactShadow(base, 0, 0, 3.48, 2.3);
  rounded(base, [0,.047,0], [3.48,.088,2.31], 0xbab9b8, .05, silver);
  rounded(base, [0,.095,0], [3.52,.072,2.34], shell, .04, silver);
  rounded(base, [0,.124,1.17], [.61,.021,.012], 0x979693, .01);
  for (const z of [-.89,-.65]) rounded(base,[1.762,.084,z],[.009,.036,.128],0x383637,.01);
  rounded(base,[1.762,.084,-.23],[.009,.02,.298],0x36363a,.01);

  // Recessed keyboard, staggered keys, speaker grilles and trackpad.
  rounded(base, [0,.135,-.37], [2.96,.018,1.17], 0x242328, .01);
  const rows = [
    Array(14).fill(1), [1,1,1,1,1,1,1,1,1,1,1,1,1,1.55],
    [1.45,1,1,1,1,1,1,1,1,1,1,1,1,1], [1.75,1,1,1,1,1,1,1,1,1,1,1,1.75],
    [2.25,1,1,1,1,1,1,1,1,1,1,2.25], [1,1,1,1.3,5.2,1.3,1,1,1,1]
  ];
  const legends = document.createElement("canvas");
  legends.width = 1200;
  legends.height = 480;
  const ctx = legends.getContext("2d");
  ctx.fillStyle = "#fffaf1c9";
  ctx.font = "500 25px sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  const labels = ["", "`1234567890-=⌫", "⇥QWERTYUIOP[]\\", "⇪ASDFGHJKL;'↵", "⇧ZXCVBNM,./⇧", "  ⌥⌘ ⌘⌥"];
  rows.forEach((keys,row)=>{
    let x=-1.462;
    const unit=2.924 / keys.reduce((a,b)=>a+b,0);
    for (const [index, count] of keys.entries()) {
      const w=unit * count;
      rounded(base,[x+w/2,.154,-.842+row*.19],[w-.016,.029,.167],0x444348,.012);
      const key = row === 0 ? (index === 0 ? "esc" : index === 13 ? "●" : "F" + index) : labels[row][index];
      if (key) ctx.fillText(key, (x + w/2 + 1.48) * 1200/2.96, (.113 + row*.19) * 480/1.17);
      x+=w;
    }
  });
  texturePlane(base, legends, 2.96, 1.17, [0,.169,-.37], true).rotation.x=-Math.PI/2;
  for (const x of [-1.594,1.594]) {
    const dots = document.createElement("canvas");
    dots.width = 64; dots.height = 480;
    const c = dots.getContext("2d");
    c.fillStyle = "#39332f95";
    for(let i=1;i<9;i++)for(let j=0;j<66;j++) c.fillRect(i*7, j*7,4,4);
    texturePlane(base,dots,.14,1.16,[x,.132,-.354],true).rotation.x=-Math.PI/2;
  }
  rounded(base,[0,.133,.69],[1.36,.009,.812],0x999898,.004);
  rounded(base,[0,.14,.69],[1.341,.008,.789],shell,.003,silver);
  rounded(base,[0,.135,-1.097],[2.77,.08,.116],0x303035,.03);

  const lid = new THREE.Group();
  lid.name = "hinge";
  lid.position.set(0,.177,-1.10);
  base.add(lid);
  rounded(lid,[0,1.11,0],[3.52,2.234,.073],shell,.03,silver);
  rounded(lid,[0,1.115,.04],[3.49,2.208,.02],0x171719,.008);
  const screen = display(lid,3.366,2.103,[0,1.137,.052]);
  rounded(lid,[0,2.166,.056],[.296,.052,.011],0x191919,.005);
  rounded(lid,[0,2.166,.065],[.016,.016,.007],0x464347,.004);
  const labelAnchor = new THREE.Group();
  labelAnchor.position.y = 2.234;
  lid.add(labelAnchor);
  const controller = {
    labelAnchor,
    progress: 0,
    setExpanded(t) {
      this.progress = t;
      // The pivot is at the actual rear edge. A partly raised display
      // makes a portable computer identifiable even before opening it.
      lid.rotation.x = THREE.MathUtils.degToRad(42 - 58 * t);
      screen.material.color.setScalar(.125 + .875 * t);
    }
  };
  controller.setExpanded(0);
  return controller;
}
