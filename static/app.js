const populations = [
  ["West African", "#5b3523", "Broad nose, full lips, deep melanin range"],
  ["East African", "#7a4a31", "Longer facial planes, warm undertones"],
  ["Central African", "#4c2b1d", "Rounded facial geometry, rich brown tones"],
  ["North African", "#a46b46", "Olive-gold undertones, defined brow"],
  ["Yoruba", "#5a3321", "West African variation"],
  ["Amhara", "#7f4c31", "Horn of Africa variation"],
  ["Khoisan", "#9a623c", "Southern African regional traits"],
  ["Han Chinese", "#d1a06f", "East Asian eyelid and cheek structure"],
  ["Japanese", "#d7aa78", "East Asian facial balance"],
  ["Korean", "#d6a474", "East Asian soft oval structure"],
  ["Mongolian", "#c8915f", "Central/East Asian features"],
  ["South Asian", "#a86b43", "Brown-gold tone range, varied noses"],
  ["Tamil", "#8e5636", "South Indian regional variation"],
  ["Punjabi", "#b8794f", "North Indian regional variation"],
  ["Arab", "#b6794f", "West Asian features"],
  ["Persian", "#bc8056", "Iranian plateau variation"],
  ["Turkic", "#bd865d", "Central/West Asian blend"],
  ["European", "#d9a978", "Light to olive tone range"],
  ["Nordic", "#e0b98a", "Northern European variation"],
  ["Mediterranean", "#c48a5f", "Olive undertones"],
  ["Slavic", "#d4a172", "Eastern European variation"],
  ["Jewish Ashkenazi", "#c98d63", "Diaspora regional variation"],
  ["Indigenous American", "#b06f46", "Americas indigenous variation"],
  ["Maya", "#a96742", "Mesoamerican regional variation"],
  ["Quechua", "#a3613f", "Andean regional variation"],
  ["Inuit", "#c08356", "Arctic indigenous variation"],
  ["Pacific Islander", "#9a5d3d", "Oceanic features"],
  ["Polynesian", "#a46543", "Pacific regional variation"],
  ["Melanesian", "#5a3526", "Oceanic deep-tone variation"],
  ["Aboriginal Australian", "#6f432c", "Australian indigenous variation"],
  ["Negrito", "#5b3527", "Southeast Asian indigenous populations"],
  ["Ainu", "#bd8056", "Northern Japan indigenous variation"],
  ["Sami", "#d8ad7e", "Northern European indigenous variation"],
  ["Basque", "#cc9369", "Iberian regional variation"],
  ["Ossetian", "#c58a61", "Caucasus regional variation"],
  ["Georgian", "#bd8259", "Caucasus regional variation"],
  ["Tibetan", "#bf8050", "Himalayan regional variation"],
  ["Thai", "#c48758", "Mainland Southeast Asian variation"],
  ["Filipino", "#b87349", "Island Southeast Asian variation"],
  ["Malay", "#ad6c43", "Southeast Asian variation"]
].map(([name, color, note], index) => ({ name, color, note, index }));

const state = {
  selected: new Set(),
  characters: [],
  active: null,
  referenceImage: null,
  referenceFile: null,
  referenceTone: null,
  useReference: true,
  inspirationMask: null,
  detectedMaskImage: null,
  maskTool: "add",
  maskDrawing: false,
  maskPointer: null,
  maskLastPoint: null,
  maskZoom: 100,
  skinTone: "#a86b43",
  style: "cute-anime",
  prompt: "",
  templateImage: null,
  swatches: []
};

const byId = (id) => document.getElementById(id);
const raceList = byId("raceList");
const galleryGrid = byId("galleryGrid");
const errorBox = byId("errorBox");
const skinPresets = ["#f1c99c", "#d8a171", "#bd7d51", "#a4643f", "#825035", "#633927", "#47291d", "#2f1d16"];
const outfitPalettes = [
  ["#fff5f7", "#dd6d8a", "#2e2732"],
  ["#edf2ea", "#667850", "#1f2930"],
  ["#eef5ff", "#54719d", "#161c28"],
  ["#fff4d6", "#c86a56", "#4a2c2f"],
  ["#f4edfb", "#8660a6", "#29233a"],
  ["#eef1f4", "#9b7958", "#292522"]
];

function hashString(input) {
  let h = 2166136261;
  for (let i = 0; i < input.length; i += 1) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function rng(seed) {
  let value = seed >>> 0;
  return () => {
    value += 0x6D2B79F5;
    let t = value;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hexToRgb(hex) {
  const clean = hex.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(clean.slice(i, i + 2), 16));
}

function rgbToHex(rgb) {
  return `#${rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("")}`;
}

function mixColors(items, variation = 0) {
  const rgb = items.reduce((acc, item) => {
    const color = hexToRgb(item.color);
    return acc.map((value, i) => value + color[i] / items.length);
  }, [0, 0, 0]);
  return rgbToHex(rgb.map((v, i) => v + variation * (i === 2 ? 0.45 : 1)));
}

function toneDistance(a, b) {
  const ar = hexToRgb(a);
  const br = hexToRgb(b);
  return Math.sqrt(ar.reduce((sum, value, index) => sum + (value - br[index]) ** 2, 0));
}

function nearestPopulationForTone(tone) {
  return populations
    .map((item) => ({ item, distance: toneDistance(item.color, tone) }))
    .sort((a, b) => a.distance - b.distance)
    .slice(0, 2)
    .map((entry) => entry.item);
}

function showError(message) {
  errorBox.hidden = !message;
  errorBox.textContent = message || "";
}

async function refreshModelStatus() {
  const button = byId("generateBtn");
  const holder = byId("modelStatus");
  if (!button || !holder || button.dataset.generating === "true") return;
  try {
    const response = await fetch("/api/local-model-status", { cache: "no-store" });
    const status = await response.json();
    holder.textContent = status.message;
    holder.dataset.ready = String(status.ready);
    button.disabled = !status.ready;
    button.textContent = status.ready
      ? (state.characters.length ? "Generate more real images" : "Generate real images")
      : (status.hosted ? "Cloud generator not connected" : "Local model installing...");
    if (!status.ready) showError("");
    if (!status.ready && status.progress) {
      byId("progressBar").style.width = `${status.progress}%`;
      byId("progressLabel").textContent = status.message;
    }
  } catch (error) {
    holder.textContent = "Open Ollama to use local image generation";
    button.disabled = true;
  }
}

function renderRaceList(filter = "") {
  raceList.innerHTML = "";
  populations
    .filter((item) => item.name.toLowerCase().includes(filter.toLowerCase()))
    .forEach((item) => {
      const label = document.createElement("label");
      label.className = "race-option";
      label.innerHTML = `
        <input type="checkbox" value="${item.name}" ${state.selected.has(item.name) ? "checked" : ""}>
        <span class="tone-dot" style="background:${item.color}"></span>
        <span><strong>${item.name}</strong><small>${item.note}</small></span>
      `;
      label.querySelector("input").addEventListener("change", (event) => {
        event.target.checked ? state.selected.add(item.name) : state.selected.delete(item.name);
        renderSelected();
      });
      raceList.append(label);
    });
}

function renderSelected() {
  const holder = byId("selectedRaces");
  const names = [...state.selected];
  holder.innerHTML = names.length ? names.map((name) => `<button type="button" data-race="${name}">${name}</button>`).join("") : "None yet";
  holder.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => {
      state.selected.delete(button.dataset.race);
      renderSelected();
      renderRaceList(byId("raceSearch").value);
    });
  });
  byId("generationStatus").textContent = names.length >= 2 ? `${names.length}-way mix ready` : "Select 2 or more groups";
}

function buildCharacters() {
  let selected = populations.filter((item) => state.selected.has(item.name));
  if (selected.length === 0) selected = nearestPopulationForTone(state.skinTone);
  if (selected.length < 2) throw new Error("Choose at least two populations, or upload an image and choose a skin tone.");
  const seedBase = hashString(`${selected.map((item) => item.name).sort().join("|")}|${state.skinTone}|${state.style}|${state.referenceTone || ""}|${state.prompt}`);
  return Array.from({ length: 140 }, (_, index) => {
    const random = rng(seedBase + index * 104729);
    const shade = (random() - 0.5) * 42;
    const referenceBias = state.referenceTone ? mixColors([{ color: state.skinTone }, { color: state.referenceTone }], shade * 0.25) : state.skinTone;
    const palette = outfitPalettes[Math.floor(random() * outfitPalettes.length)];
    return {
      id: `RM-${(index + 1).toString().padStart(3, "0")}`,
      selected,
      skin: mixColors([{ color: referenceBias }, ...selected], shade),
      hair: random() > 0.8 ? "#eee8df" : random() > 0.62 ? "#7b4638" : random() > 0.38 ? "#2b211d" : "#151414",
      eye: random() > 0.78 ? "#67a889" : random() > 0.58 ? "#ba7030" : random() > 0.34 ? "#624832" : "#2e2620",
      faceWidth: 0.82 + random() * 0.34,
      jaw: 0.78 + random() * 0.32,
      nose: 0.74 + random() * 0.44,
      lips: 0.78 + random() * 0.42,
      eyeTilt: -0.12 + random() * 0.24,
      hairStyle: Math.floor(random() * 6),
      outfit: palette,
      prop: random() > 0.56 ? "blaster" : random() > 0.32 ? "wand" : "none",
      pose: random() > 0.5 ? -1 : 1,
      prompt: state.prompt,
      style: state.style,
      referenceTone: state.referenceTone,
      seed: seedBase + index
    };
  });
}

function drawBlob(ctx, x, y, rx, ry, color, alpha = 1, rotation = 0) {
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.ellipse(x, y, rx, ry, rotation, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawUpperBody(ctx, person, w, h, style) {
  const [base, accent, dark] = person.outfit;
  ctx.fillStyle = dark;
  ctx.beginPath();
  ctx.moveTo(w * 0.28, h * 0.96);
  ctx.quadraticCurveTo(w * 0.36, h * 0.68, w * 0.5, h * 0.68);
  ctx.quadraticCurveTo(w * 0.64, h * 0.68, w * 0.72, h * 0.96);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = base;
  ctx.beginPath();
  ctx.moveTo(w * 0.37, h * 0.95);
  ctx.lineTo(w * 0.43, h * 0.72);
  ctx.quadraticCurveTo(w * 0.5, h * 0.79, w * 0.57, h * 0.72);
  ctx.lineTo(w * 0.63, h * 0.95);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = accent;
  ctx.lineWidth = w * 0.016;
  ctx.beginPath();
  ctx.moveTo(w * 0.39, h * 0.76);
  ctx.quadraticCurveTo(w * 0.5, h * 0.84, w * 0.61, h * 0.76);
  ctx.stroke();
  if (style === "professional-photo") {
    ctx.fillStyle = "#1e252a";
    ctx.fillRect(w * 0.41, h * 0.72, w * 0.18, h * 0.24);
  }
}

function drawHair(ctx, person, w, h, style) {
  const big = ["cute-anime", "anime"].includes(style);
  ctx.fillStyle = person.hair;
  ctx.beginPath();
  ctx.ellipse(w * 0.5, h * 0.34, w * (big ? 0.19 : 0.16) * person.faceWidth, h * (big ? 0.22 : 0.19), 0, 0, Math.PI * 2);
  ctx.fill();
  if ([1, 3, 5].includes(person.hairStyle)) {
    [-1, 1].forEach((side) => {
      ctx.beginPath();
      ctx.ellipse(w * (0.5 + side * 0.135), h * 0.43, w * 0.075, h * 0.25, side * 0.18, 0, Math.PI * 2);
      ctx.fill();
    });
  }
  if ([2, 4].includes(person.hairStyle)) {
    [-1, 1].forEach((side) => {
      ctx.beginPath();
      ctx.arc(w * (0.5 + side * 0.16), h * 0.28, w * 0.07, 0, Math.PI * 2);
      ctx.fill();
    });
  }
  ctx.fillStyle = "rgba(255,255,255,.28)";
  ctx.beginPath();
  ctx.ellipse(w * 0.45, h * 0.255, w * 0.07, h * 0.018, -0.35, 0, Math.PI * 2);
  ctx.fill();
}

function drawProp(ctx, person, w, h, feature) {
  const wantsWeapon = feature === "weapon" || /gun|weapon|rifle|robot|creator|prop/i.test(person.prompt || "") || person.prop === "blaster";
  if (wantsWeapon) {
    ctx.save();
    ctx.translate(w * 0.34, h * 0.65);
    ctx.rotate(-0.35 * person.pose);
    ctx.fillStyle = "#202831";
    ctx.fillRect(0, 0, w * 0.32, h * 0.047);
    ctx.fillRect(w * 0.18, h * 0.032, w * 0.08, h * 0.12);
    ctx.fillStyle = "#5b6874";
    ctx.fillRect(w * 0.08, -h * 0.025, w * 0.12, h * 0.026);
    ctx.fillStyle = "#11161b";
    ctx.fillRect(w * 0.3, h * 0.01, w * 0.08, h * 0.025);
    ctx.restore();
  } else if (person.prop === "wand" || feature === "sparkles") {
    ctx.strokeStyle = "#705a2f";
    ctx.lineWidth = w * 0.01;
    ctx.beginPath();
    ctx.moveTo(w * 0.68, h * 0.59);
    ctx.lineTo(w * 0.82, h * 0.42);
    ctx.stroke();
    for (let i = 0; i < 5; i += 1) drawBlob(ctx, w * (0.76 + i * 0.025), h * (0.35 + (i % 2) * 0.04), w * 0.01, h * 0.01, "#f3c84e", 0.9);
  }
}

function drawPortrait(canvas, person, edits = {}) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  const shade = Number(edits.shade || 0);
  const widthEdit = Number(edits.width || 0) / 100;
  const skin = mixColors([{ color: person.skin }], shade);
  const style = person.style || "realistic";
  const anime = ["cute-anime", "anime"].includes(style);
  const random = rng(person.seed + 1001);
  ctx.clearRect(0, 0, w, h);
  const bg = ctx.createLinearGradient(0, 0, w, h);
  bg.addColorStop(0, style === "fantasy" ? "#dce8fb" : style === "oil" ? "#efe0c8" : style === "concept" ? "#f5f1e8" : "#f7fbff");
  bg.addColorStop(1, anime ? "#fff0f6" : style === "professional-photo" ? "#d9dde0" : "#f7ede6");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);
  for (let i = 0; i < 18; i += 1) {
    drawBlob(ctx, random() * w, random() * h, w * (0.012 + random() * 0.032), h * (0.012 + random() * 0.032), i % 2 ? "#ffffff" : "#ffdfe8", 0.16);
  }
  if (style === "sheet") {
    ctx.fillStyle = "rgba(255,255,255,.74)";
    ctx.fillRect(w * 0.08, h * 0.08, w * 0.84, h * 0.78);
    ctx.strokeStyle = "rgba(31,35,36,.14)";
    ctx.strokeRect(w * 0.08, h * 0.08, w * 0.84, h * 0.78);
  }
  drawUpperBody(ctx, person, w, h, style);
  drawProp(ctx, person, w, h, edits.feature);
  drawHair(ctx, person, w, h, style);
  ctx.fillStyle = skin;
  ctx.beginPath();
  ctx.ellipse(w / 2, h * 0.39, w * (0.125 * person.faceWidth + widthEdit), anime ? h * 0.155 : h * 0.145, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillRect(w * 0.455, h * 0.52, w * 0.09, h * 0.18);
  if (style === "fantasy") {
    ctx.fillStyle = skin;
    [-1, 1].forEach((side) => {
      ctx.beginPath();
      ctx.moveTo(w / 2 + side * w * 0.18, h * 0.42);
      ctx.lineTo(w / 2 + side * w * 0.32, h * 0.35);
      ctx.lineTo(w / 2 + side * w * 0.19, h * 0.49);
      ctx.closePath();
      ctx.fill();
    });
  }
  ctx.fillStyle = "#f6f0ea";
  [-1, 1].forEach((side) => {
    ctx.save();
    ctx.translate(w / 2 + side * w * 0.058, h * 0.365);
    ctx.rotate(person.eyeTilt * side);
    ctx.beginPath();
    ctx.ellipse(0, 0, anime ? w * 0.045 : w * 0.032, anime ? h * 0.03 : h * 0.019, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = person.eye;
    ctx.beginPath();
    ctx.arc(0, 0, anime ? w * 0.018 : w * 0.011, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.arc(-w * 0.006, -h * 0.008, w * 0.006, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    ctx.fillStyle = "#f6f0ea";
  });
  ctx.strokeStyle = "rgba(45,31,25,.55)";
  ctx.lineWidth = w * 0.01;
  ctx.beginPath();
  if (edits.feature === "lizard") {
    ctx.moveTo(w * 0.5, h * 0.45);
    ctx.quadraticCurveTo(w * 0.55, h * 0.52, w * 0.49, h * 0.56);
    ctx.moveTo(w * 0.485, h * 0.545);
    ctx.lineTo(w * 0.47, h * 0.56);
    ctx.moveTo(w * 0.515, h * 0.545);
    ctx.lineTo(w * 0.535, h * 0.56);
  } else {
    ctx.moveTo(w * 0.5, h * 0.45);
    ctx.quadraticCurveTo(w * (0.5 + person.nose * 0.012), h * 0.435, w * 0.49, h * 0.47);
    ctx.moveTo(w * 0.47, h * 0.505);
    ctx.quadraticCurveTo(w * 0.5, h * 0.525, w * 0.53, h * 0.505);
  }
  ctx.stroke();
  ctx.fillStyle = "rgba(115,54,48,.65)";
  ctx.beginPath();
  ctx.ellipse(w / 2, h * 0.505, w * 0.03 * person.lips, h * 0.009, 0, 0, Math.PI * 2);
  ctx.fill();
  if (style === "editorial") {
    ctx.strokeStyle = "rgba(255,255,255,.58)";
    ctx.lineWidth = w * 0.008;
    ctx.beginPath();
    ctx.arc(w * 0.5, h * 0.46, w * 0.235, Math.PI * 0.16, Math.PI * 0.78);
    ctx.stroke();
  }
  if (edits.feature === "freckles") {
    const freckleRandom = rng(person.seed + 99);
    ctx.fillStyle = "rgba(92,50,34,.42)";
    for (let i = 0; i < 44; i += 1) {
      ctx.beginPath();
      ctx.arc(w * (0.42 + freckleRandom() * 0.16), h * (0.39 + freckleRandom() * 0.08), w * 0.0035, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  if (style === "oil") {
    ctx.globalAlpha = 0.16;
    ctx.strokeStyle = "#4c392f";
    ctx.lineWidth = w * 0.008;
    for (let i = 0; i < 42; i += 1) {
      ctx.beginPath();
      ctx.moveTo(random() * w, random() * h);
      ctx.lineTo(random() * w, random() * h);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }
  if (style === "concept") {
    ctx.globalCompositeOperation = "multiply";
    ctx.strokeStyle = "rgba(55,48,42,.28)";
    ctx.lineWidth = w * 0.004;
    for (let i = 0; i < 20; i += 1) {
      ctx.beginPath();
      ctx.arc(w * 0.5, h * 0.42, w * (0.09 + random() * 0.2), 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.globalCompositeOperation = "source-over";
  }
  ctx.fillStyle = "#2d241f";
  ctx.font = `${Math.floor(w * 0.036)}px Inter, sans-serif`;
  ctx.fillText(person.id, w * 0.055, h * 0.93);
  ctx.font = `${Math.floor(w * 0.024)}px Inter, sans-serif`;
  ctx.fillText(style.replace(/^\w/, (letter) => letter.toUpperCase()), w * 0.055, h * 0.965);
}

function renderGallery() {
  galleryGrid.innerHTML = "";
  state.characters.forEach((person) => {
    const card = document.createElement("button");
    card.className = "character-card";
    card.type = "button";
    if (person.imageUrl) {
      const image = document.createElement("img");
      image.src = person.imageUrl;
      image.alt = `${person.id} generated character`;
      card.append(image);
    } else {
      const canvas = document.createElement("canvas");
      canvas.width = 420;
      canvas.height = 560;
      drawPortrait(canvas, person);
      card.append(canvas);
    }
    card.insertAdjacentHTML("beforeend", `<strong>${person.id}</strong><span>${person.selected.map((i) => i.name).join(" + ")}</span>`);
    card.addEventListener("click", () => selectCharacter(person));
    galleryGrid.append(card);
  });
}

async function generateCharacters() {
  try {
    showError("");
    const editsInspiration = byId("styleSelect").value === "none";
    const useReference = Boolean(byId("referenceGuidance")?.checked);
    if (editsInspiration && (!state.referenceFile || !useReference)) throw new Error("Turn on image reference and upload an inspiration image before using None mode.");
    let selected = populations.filter((item) => state.selected.has(item.name));
    if (!editsInspiration && selected.length === 0) selected = nearestPopulationForTone(state.skinTone);
    if (!editsInspiration && selected.length < 2) throw new Error("Choose at least two populations, or select a skin tone to use its closest mix.");
    const count = Number(byId("batchCount").value || 1);
    byId("generateBtn").disabled = true;
    byId("generateBtn").dataset.generating = "true";
    byId("generateBtn").textContent = "Generating...";
    const startIndex = state.characters.length;
    for (let i = 0; i < count; i += 1) {
      const number = startIndex + i + 1;
      byId("progressLabel").textContent = editsInspiration
        ? `Local AI is swapping the inspiration skin tone ${i + 1} of ${count}...`
        : `Local AI is rendering image ${i + 1} of ${count}...`;
      byId("progressBar").style.width = `${(i / count) * 100}%`;
      const form = new FormData();
      form.append("prompt", state.prompt);
      form.append("style", byId("styleSelect").selectedOptions[0].textContent);
      form.append("skin_tone", state.skinTone);
      form.append("populations", selected.map((item) => item.name).join(", "));
      form.append("variation", String(number));
      form.append("image_size", byId("imageSize").value);
      if (useReference && state.referenceFile) form.append("reference", state.referenceFile);
      if (useReference && state.referenceFile && state.inspirationMask) form.append("skin_mask", await inspirationMaskBlob(), "skin-mask.png");
      const response = await fetch("/api/generate-character", { method: "POST", body: form });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Real image generation failed.");
      const plans = buildCharacters();
      const person = {
        ...plans[(number - 1) % plans.length],
        id: `RM-${String(number).padStart(3, "0")}`,
        imageUrl: result.image,
        selected: editsInspiration ? [{ name: `Skin swap ${state.skinTone}` }] : selected
      };
      state.characters.push(person);
      renderGallery();
      selectCharacter(person);
      byId("progressBar").style.width = `${((i + 1) / count) * 100}%`;
    }
    byId("progressLabel").textContent = `${state.characters.length} real image${state.characters.length === 1 ? "" : "s"} ready. Generate again for more.`;
    byId("generationStatus").textContent = "Local render complete";
  } catch (error) {
    showError(error.message);
    byId("progressLabel").textContent = "Generation stopped";
  } finally {
    byId("generateBtn").dataset.generating = "false";
    await refreshModelStatus();
  }
}

function selectCharacter(person) {
  state.active = person;
  ["shadeControl", "brightnessControl", "contrastControl", "saturationControl", "warmthControl", "detailControl", "widthControl", "heightControl"].forEach((id) => {
    byId(id).value = "0";
  });
  byId("editorWorkbench").hidden = false;
  redrawEditor();
  recolorTemplate();
}

async function redrawEditor() {
  if (!state.active) return;
  if (state.active.imageUrl) {
    const canvas = byId("editorCanvas");
    const ctx = canvas.getContext("2d");
    const image = await loadImageUrl(state.active.imageUrl);
    const shade = Number(byId("shadeControl").value);
    const brightness = Number(byId("brightnessControl").value);
    const contrast = Number(byId("contrastControl").value) + Number(byId("detailControl").value) * 0.45;
    const saturation = Number(byId("saturationControl").value);
    const warmth = Number(byId("warmthControl").value);
    const width = 1 + Number(byId("widthControl").value) / 200;
    const height = 1 + Number(byId("heightControl").value) / 200;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.save();
    ctx.filter = `brightness(${100 + shade * 0.35 + brightness}%) contrast(${100 + contrast}%) saturate(${100 + saturation}%)`;
    ctx.translate(canvas.width / 2, 0);
    ctx.scale(width, height);
    ctx.drawImage(image, -canvas.width / (2 * width), 0, canvas.width / width, canvas.height / height);
    ctx.restore();
    if (warmth !== 0) {
      ctx.save();
      ctx.globalCompositeOperation = "source-atop";
      ctx.globalAlpha = Math.min(.18, Math.abs(warmth) / 170);
      ctx.fillStyle = warmth > 0 ? "#ff7b38" : "#5a8dff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.restore();
    }
    return;
  }
  drawPortrait(byId("editorCanvas"), state.active, {
    shade: byId("shadeControl").value,
    width: byId("widthControl").value,
    feature: "none"
  });
}

function loadImageUrl(src) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("Could not open the generated image."));
    image.src = src;
  });
}

function drawEditorFeature(ctx, canvas, feature) {
  if (feature === "none") return;
  const x = canvas.width / 2;
  const y = canvas.height * 0.43;
  ctx.save();
  if (feature === "freckles") {
    ctx.fillStyle = "rgba(82,38,25,.45)";
    for (let i = 0; i < 36; i += 1) {
      const angle = i * 2.4;
      ctx.beginPath();
      ctx.arc(x + Math.sin(angle) * (45 + (i % 7) * 9), y + Math.cos(angle * 1.7) * 35, 3, 0, Math.PI * 2);
      ctx.fill();
    }
  } else if (feature === "lizard") {
    ctx.fillStyle = "rgba(82,135,72,.72)";
    ctx.beginPath();
    ctx.moveTo(x, y - 18);
    ctx.quadraticCurveTo(x + 82, y + 90, x, y + 135);
    ctx.quadraticCurveTo(x - 82, y + 90, x, y - 18);
    ctx.fill();
  } else if (feature === "sparkles") {
    ctx.fillStyle = "rgba(255,215,80,.9)";
    for (let i = 0; i < 14; i += 1) ctx.fillRect((i * 193) % canvas.width, (i * 271) % canvas.height, 12, 12);
  }
  ctx.restore();
}

function saveCanvas(canvas, name) {
  try {
    const link = document.createElement("a");
    link.download = name;
    link.href = canvas.toDataURL("image/png");
    link.click();
  } catch (error) {
    showError("Export failed. Try a smaller uploaded image or refresh the page.");
  }
}

function loadImage(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Could not read that image file."));
    img.src = URL.createObjectURL(file);
  });
}

function drawReferencePreview(img, tone = state.referenceTone) {
  const canvas = byId("referencePreview");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#f6f2ea";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (img) {
    const scale = Math.min(canvas.width / img.width, canvas.height / img.height);
    const drawWidth = img.width * scale;
    const drawHeight = img.height * scale;
    ctx.drawImage(img, (canvas.width - drawWidth) / 2, (canvas.height - drawHeight) / 2, drawWidth, drawHeight);
  }
  if (tone) {
    ctx.fillStyle = tone;
    ctx.beginPath();
    ctx.arc(canvas.width - 34, canvas.height - 34, 20, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "white";
    ctx.lineWidth = 4;
    ctx.stroke();
  } else {
    ctx.fillStyle = "#6b6f72";
    ctx.font = "22px Inter, sans-serif";
    ctx.fillText("Upload image", 24, canvas.height / 2);
  }
}

function drawSimpleMaskEditor() {
  const canvas = byId("simpleMaskCanvas");
  if (!canvas || !state.referenceImage || !state.inspirationMask) return;
  canvas.width = state.referenceImage.naturalWidth;
  canvas.height = state.referenceImage.naturalHeight;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(state.referenceImage, 0, 0, canvas.width, canvas.height);
  // Build the red mask on its own transparent layer. Applying source-in directly
  // to the display canvas also uses the photograph's opaque pixels and turns the
  // entire editor pink.
  const overlay = document.createElement("canvas");
  overlay.width = canvas.width;
  overlay.height = canvas.height;
  const overlayCtx = overlay.getContext("2d", { willReadFrequently: true });
  overlayCtx.drawImage(state.inspirationMask, 0, 0, canvas.width, canvas.height);
  // A PNG mask contains opaque black and white pixels. Canvas compositing uses
  // alpha—not brightness—so convert luminance into alpha explicitly.
  const selection = overlayCtx.getImageData(0, 0, canvas.width, canvas.height);
  for (let i = 0; i < selection.data.length; i += 4) {
    const alpha = Math.round(selection.data[i] * .75 + selection.data[i + 1] * .15 + selection.data[i + 2] * .10);
    selection.data[i] = 237;
    selection.data[i + 1] = 41;
    selection.data[i + 2] = 69;
    selection.data[i + 3] = alpha;
  }
  overlayCtx.putImageData(selection, 0, 0);
  ctx.save();
  ctx.globalAlpha = .38;
  ctx.drawImage(overlay, 0, 0);
  ctx.restore();
  if (state.maskPointer) {
    const radius = Number(byId("simpleMaskSize").value) * canvas.width / canvas.clientWidth / 2;
    ctx.save();
    ctx.beginPath();
    ctx.arc(state.maskPointer[0], state.maskPointer[1], radius, 0, Math.PI * 2);
    ctx.lineWidth = Math.max(2, canvas.width / canvas.clientWidth * 2);
    ctx.strokeStyle = "white";
    ctx.shadowColor = "rgba(0,0,0,.85)";
    ctx.shadowBlur = 4;
    ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.setLineDash([8, 6]);
    ctx.strokeStyle = state.maskTool === "add" ? "#00a58f" : "#ed2945";
    ctx.stroke();
    ctx.restore();
  }
}

function applyMaskZoom(value, centerView = false) {
  state.maskZoom = Math.max(100, Math.min(400, Number(value) || 100));
  const canvas = byId("simpleMaskCanvas");
  const viewport = byId("simpleMaskViewport");
  byId("maskZoom").value = String(state.maskZoom);
  byId("maskZoomValue").textContent = `${state.maskZoom}%`;
  canvas.style.width = `${state.maskZoom}%`;
  if (centerView && viewport) {
    requestAnimationFrame(() => {
      viewport.scrollLeft = (viewport.scrollWidth - viewport.clientWidth) / 2;
      viewport.scrollTop = (viewport.scrollHeight - viewport.clientHeight) / 2;
    });
  }
  drawSimpleMaskEditor();
}

async function detectInspirationMask() {
  if (!state.referenceFile || !state.referenceImage) return;
  const data = new FormData(); data.append("reference", state.referenceFile);
  const response = await fetch("/api/face-mask", { method: "POST", body: data });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Face tracking failed.");
  const detected = await loadImageUrl(result.mask);
  state.detectedMaskImage = detected;
  const mask = document.createElement("canvas");
  mask.width = state.referenceImage.naturalWidth; mask.height = state.referenceImage.naturalHeight;
  mask.getContext("2d").drawImage(detected, 0, 0, mask.width, mask.height);
  state.inspirationMask = mask;
  byId("adjustInspirationMask").disabled = !byId("referenceGuidance")?.checked;
  drawSimpleMaskEditor();
}

function simpleMaskPoint(event) {
  const canvas = byId("simpleMaskCanvas"), rect = canvas.getBoundingClientRect();
  return [(event.clientX - rect.left) * canvas.width / rect.width, (event.clientY - rect.top) * canvas.height / rect.height];
}

function paintSimpleMask(event) {
  if (!state.maskDrawing || !state.inspirationMask) return;
  const [x, y] = simpleMaskPoint(event), display = byId("simpleMaskCanvas");
  const radius = Number(byId("simpleMaskSize").value) * display.width / display.clientWidth / 2;
  const ctx = state.inspirationMask.getContext("2d");
  ctx.strokeStyle = state.maskTool === "add" ? "white" : "black";
  ctx.fillStyle = ctx.strokeStyle;
  ctx.lineWidth = radius * 2;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  if (state.maskLastPoint) {
    ctx.beginPath();
    ctx.moveTo(state.maskLastPoint[0], state.maskLastPoint[1]);
    ctx.lineTo(x, y);
    ctx.stroke();
  } else {
    ctx.beginPath(); ctx.arc(x, y, radius, 0, Math.PI * 2); ctx.fill();
  }
  state.maskLastPoint = [x, y];
  state.maskPointer = [x, y];
  drawSimpleMaskEditor();
}

function inspirationMaskBlob() {
  return new Promise((resolve) => state.inspirationMask?.toBlob(resolve, "image/png"));
}

function applyFaceTrackAdjustment() {
  if (!state.detectedMaskImage || !state.inspirationMask) return;
  const canvas = state.inspirationMask, ctx = canvas.getContext("2d");
  const dx = Number(byId("faceTrackX").value) / 100 * canvas.width;
  const dy = Number(byId("faceTrackY").value) / 100 * canvas.height;
  const sx = Number(byId("faceTrackWidth").value) / 100;
  const sy = Number(byId("faceTrackHeight").value) / 100;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.save(); ctx.translate(canvas.width / 2 + dx, canvas.height / 2 + dy); ctx.scale(sx, sy);
  ctx.drawImage(state.detectedMaskImage, -canvas.width / 2, -canvas.height / 2, canvas.width, canvas.height); ctx.restore();
  drawSimpleMaskEditor();
}

function pickToneAt(event) {
  const [x, y] = simpleMaskPoint(event), sample = document.createElement("canvas");
  sample.width = 1; sample.height = 1;
  sample.getContext("2d").drawImage(state.referenceImage, Math.floor(x), Math.floor(y), 1, 1, 0, 0, 1, 1);
  const data = sample.getContext("2d").getImageData(0, 0, 1, 1).data;
  state.skinTone = rgbToHex([data[0], data[1], data[2]]);
  state.referenceTone = state.skinTone;
  byId("skinTonePicker").value = state.skinTone;
  drawReferencePreview(state.referenceImage, state.skinTone);
  renderSkinPresets();
  showError("");
}

function sampleDominantSkinTone(img) {
  const canvas = document.createElement("canvas");
  canvas.width = 90;
  canvas.height = 90;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
  const samples = [];
  for (let i = 0; i < data.length; i += 16) {
    const r = data[i];
    const g = data[i + 1];
    const b = data[i + 2];
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    if (r > 45 && g > 28 && b > 18 && r >= b && max - min > 12) samples.push([r, g, b]);
  }
  const pool = samples.length ? samples : Array.from({ length: data.length / 4 }, (_, index) => [data[index * 4], data[index * 4 + 1], data[index * 4 + 2]]);
  const median = [0, 1, 2].map((channel) => pool.map((rgb) => rgb[channel]).sort((a, b) => a - b)[Math.floor(pool.length / 2)]);
  return rgbToHex(median);
}

function renderSkinPresets() {
  const holder = byId("skinPresets");
  if (!holder) return;
  holder.innerHTML = skinPresets.map((color) => `<button type="button" style="background:${color}" aria-label="Use ${color}" ${color === state.skinTone ? "data-active=\"true\"" : ""}></button>`).join("");
  holder.querySelectorAll("button").forEach((button, index) => {
    button.addEventListener("click", () => {
      state.skinTone = skinPresets[index];
      byId("skinTonePicker").value = state.skinTone;
      renderSkinPresets();
    });
  });
}

function recolorTemplate() {
  const canvas = byId("templateCanvas");
  if (byId("skinStudio")) return;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!state.templateImage || !state.active) return;
  ctx.drawImage(state.templateImage, 0, 0, canvas.width, canvas.height);
  ctx.globalCompositeOperation = "multiply";
  ctx.fillStyle = state.swatches[0] || state.active.skin;
  ctx.globalAlpha = 0.58;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.globalCompositeOperation = "source-over";
  ctx.globalAlpha = 1;
}

function renderSwatches(colors) {
  state.swatches = colors.slice(0, 16);
  byId("swatchLibrary").innerHTML = state.swatches.map((color) => `<button type="button" style="background:${color}" aria-label="Apply ${color}"></button>`).join("");
  byId("swatchLibrary").querySelectorAll("button").forEach((button, index) => {
    button.addEventListener("click", () => {
      state.swatches.unshift(state.swatches.splice(index, 1)[0]);
      state.skinTone = state.swatches[0];
      byId("skinTonePicker").value = state.skinTone;
      renderSkinPresets();
      renderSwatches(state.swatches);
      recolorTemplate();
    });
  });
}

function sampleImageSwatches(img) {
  const canvas = document.createElement("canvas");
  canvas.width = 80;
  canvas.height = 80;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(img, 0, 0, 80, 80);
  const data = ctx.getImageData(0, 0, 80, 80).data;
  const colors = [];
  for (let i = 0; i < data.length; i += 400) colors.push(rgbToHex([data[i], data[i + 1], data[i + 2]]));
  return [...new Set(colors)];
}

renderRaceList();
renderSelected();
renderSkinPresets();
drawReferencePreview(null);
refreshModelStatus();
setInterval(refreshModelStatus, 15000);
byId("raceSearch")?.addEventListener("input", (event) => renderRaceList(event.target.value));
byId("generateBtn")?.addEventListener("click", generateCharacters);
byId("styleSelect")?.addEventListener("change", (event) => {
  state.style = event.target.value;
  const guidance = byId("referenceGuidance");
  guidance.checked = state.style === "none";
  guidance.disabled = state.style !== "none";
  guidance.dispatchEvent(new Event("change"));
});
byId("promptInput")?.addEventListener("input", (event) => {
  state.prompt = event.target.value;
});
byId("skinTonePicker")?.addEventListener("input", (event) => {
  state.skinTone = event.target.value;
  renderSkinPresets();
});
byId("sampleToneBtn")?.addEventListener("click", () => {
  if (!state.referenceTone) {
    showError("Upload an inspiration image first, then use its sampled skin tone.");
    return;
  }
  state.skinTone = state.referenceTone;
  byId("skinTonePicker").value = state.skinTone;
  renderSkinPresets();
  showError("");
});
byId("clearBtn")?.addEventListener("click", () => {
  state.selected.clear();
  state.characters = [];
  galleryGrid.innerHTML = "";
  renderSelected();
  renderRaceList(byId("raceSearch").value);
});
byId("referenceUpload")?.addEventListener("change", async (event) => {
  try {
    const file = event.target.files[0];
    if (!file) return;
    state.referenceFile = file;
    state.referenceImage = await loadImage(file);
    state.referenceTone = sampleDominantSkinTone(state.referenceImage);
    state.skinTone = state.referenceTone;
    byId("skinTonePicker").value = state.skinTone;
    drawReferencePreview(state.referenceImage);
    renderSkinPresets();
    state.inspirationMask = null;
    byId("adjustInspirationMask").disabled = true;
    byId("simpleMaskEditor").hidden = true;
    await detectInspirationMask();
    showError("");
  } catch (error) {
    showError(error.message);
  }
});
byId("adjustInspirationMask")?.addEventListener("click", () => {
  const editor = byId("simpleMaskEditor"); editor.hidden = !editor.hidden;
  byId("adjustInspirationMask").setAttribute("aria-expanded", String(!editor.hidden));
  if (!editor.hidden) drawSimpleMaskEditor();
});
byId("referenceGuidance")?.addEventListener("change", (event) => {
  state.useReference = event.target.checked;
  const adjust = byId("adjustInspirationMask");
  adjust.disabled = !state.useReference || !state.referenceImage;
  adjust.textContent = state.useReference
    ? "Manually add or remove skin area"
    : "Red area reference is OFF";
  if (!state.useReference) {
    byId("simpleMaskEditor").hidden = true;
    adjust.setAttribute("aria-expanded", "false");
  }
  showError("");
});
byId("simpleMaskAdd")?.addEventListener("click", () => {
  state.maskTool = "add"; byId("simpleMaskAdd").classList.add("active"); byId("simpleMaskRemove").classList.remove("active"); byId("simpleTonePick").classList.remove("active");
});
byId("simpleMaskRemove")?.addEventListener("click", () => {
  state.maskTool = "remove"; byId("simpleMaskRemove").classList.add("active"); byId("simpleMaskAdd").classList.remove("active"); byId("simpleTonePick").classList.remove("active");
});
byId("simpleTonePick")?.addEventListener("click", () => {
  state.maskTool = "pick"; byId("simpleTonePick").classList.add("active"); byId("simpleMaskAdd").classList.remove("active"); byId("simpleMaskRemove").classList.remove("active");
});
byId("simpleMaskCanvas")?.addEventListener("pointerdown", (event) => {
  if (state.maskTool === "pick") { pickToneAt(event); return; }
  state.maskDrawing = true; state.maskLastPoint = null; event.currentTarget.setPointerCapture(event.pointerId); paintSimpleMask(event);
});
byId("simpleMaskCanvas")?.addEventListener("pointermove", (event) => {
  state.maskPointer = simpleMaskPoint(event);
  if (state.maskDrawing) paintSimpleMask(event); else drawSimpleMaskEditor();
});
byId("simpleMaskCanvas")?.addEventListener("pointerleave", () => {
  state.maskPointer = null; state.maskDrawing = false; state.maskLastPoint = null; drawSimpleMaskEditor();
});
byId("simpleMaskCanvas")?.addEventListener("pointerup", () => {
  state.maskDrawing = false; state.maskLastPoint = null;
});
byId("simpleMaskSize")?.addEventListener("input", drawSimpleMaskEditor);
byId("maskZoom")?.addEventListener("input", (event) => applyMaskZoom(event.target.value));
byId("maskZoomIn")?.addEventListener("click", () => applyMaskZoom(state.maskZoom + 25, true));
byId("maskZoomOut")?.addEventListener("click", () => applyMaskZoom(state.maskZoom - 25, true));
byId("maskZoomReset")?.addEventListener("click", () => {
  applyMaskZoom(100);
  byId("simpleMaskViewport").scrollTo({ left: 0, top: 0, behavior: "smooth" });
});
byId("simpleMaskReset")?.addEventListener("click", () => {
  if (!state.detectedMaskImage || !state.inspirationMask) return;
  byId("faceTrackX").value = "0"; byId("faceTrackY").value = "0";
  byId("faceTrackWidth").value = "100"; byId("faceTrackHeight").value = "100";
  applyFaceTrackAdjustment();
});
["faceTrackX", "faceTrackY", "faceTrackWidth", "faceTrackHeight"].forEach((id) => byId(id)?.addEventListener("input", applyFaceTrackAdjustment));
["shadeControl", "brightnessControl", "contrastControl", "saturationControl", "warmthControl", "detailControl", "widthControl", "heightControl"].forEach((id) => byId(id)?.addEventListener("input", redrawEditor));
byId("editSkinArea")?.addEventListener("click", () => {
  if (!state.referenceImage || !state.inspirationMask) {
    showError("Upload an inspiration image first, then adjust its selected skin area.");
    byId("referenceUpload")?.focus();
    return;
  }
  const editor = byId("simpleMaskEditor");
  editor.hidden = false;
  byId("adjustInspirationMask").setAttribute("aria-expanded", "true");
  drawSimpleMaskEditor();
  byId("adjustInspirationMask").scrollIntoView({ behavior: "smooth", block: "center" });
});
byId("saveEdited")?.addEventListener("click", () => saveCanvas(byId("editorCanvas"), `${state.active?.id || "race-mixer"}-edited.png`));
byId("templateUpload")?.addEventListener("change", async (event) => {
  if (byId("skinStudio")) return;
  try {
    state.templateImage = await loadImage(event.target.files[0]);
    recolorTemplate();
  } catch (error) {
    showError(error.message);
  }
});
byId("swatchUpload")?.addEventListener("change", async (event) => {
  try {
    const file = event.target.files[0];
    if (!file) return;
    if (file.type.startsWith("image/")) renderSwatches(sampleImageSwatches(await loadImage(file)));
    else renderSwatches((await file.text()).match(/#[0-9a-f]{6}/gi) || []);
  } catch (error) {
    showError("Color library import failed. Use an image, CSV, TXT, or hex colors like #c2875d.");
  }
});

const legacyForm = document.querySelector(".upload-panel");
if (legacyForm) legacyForm.addEventListener("submit", () => legacyForm.classList.add("is-processing"));

// Reference masks belong to explicit edit mode only. All visual generation
// styles begin from noise and produce a new image.
if (byId("styleSelect") && byId("referenceGuidance")) {
  byId("referenceGuidance").disabled = byId("styleSelect").value !== "none";
  byId("referenceGuidance").checked = byId("styleSelect").value === "none";
  state.useReference = byId("referenceGuidance").checked;
}
