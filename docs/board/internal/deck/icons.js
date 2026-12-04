const React = require("react"); const { renderToStaticMarkup } = require("react-dom/server"); const sharp = require("sharp");
const fa = require("react-icons/fa6");
const names = ["FaFileSignature","FaEye","FaDoorClosed","FaArrowsRotate","FaUserGroup","FaLayerGroup","FaLock","FaMagnifyingGlassChart","FaHourglassHalf","FaUserCheck","FaUsers","FaIdBadge","FaKey","FaDoorOpen","FaCheck","FaTriangleExclamation","FaFingerprint","FaServer"];
const colors = { w: "#FFFFFF", d: "#0E2A2B", t: "#1F5F5B" };
(async () => { for (const n of names) { if (!fa[n]) { console.log("missing", n); continue; }
  for (const [k, c] of Object.entries(colors)) { const svg = renderToStaticMarkup(React.createElement(fa[n], { color: c, size: 256 }));
    await sharp(Buffer.from(svg)).resize(256, 256).png().toFile(`art/i-${n}-${k}.png`); } } console.log("icons ok"); })();
