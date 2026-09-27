(() => {
  const root = document.getElementById("skinStudio");
  if (!root) return;
  const $ = (id) => document.getElementById(id);
  const studio = { referenceFile: null, targetFile: null, target: null, mask: null, result: null, tool: "brush", history: [], future: [], drawing: false };
  const shades = [
    ["Lighter", 1.18, 5, 0], ["Deeper", .76, -4, 1], ["Warmer", 1.0, 9, -5],
    ["Cooler", 1.0, -5, 9], ["Neutral", 1.0, 0, 0]
  ];
  let chosenShade = "Neutral";

  function setStudioOpen(open) {
    root.hidden = !open;
    const launcher = $("openSkinStudio");
    if (launcher) {
      launcher.hidden = open;
      launcher.setAttribute("aria-expanded", String(open));
    }
    if (open) {
      root.scrollIntoView({ behavior: "smooth", block: "start" });
      window.setTimeout(() => $("skinReferenceUpload").focus(), 250);
    } else {
      if (launcher) { launcher.hidden = false; launcher.focus(); }
    }
  }

  const hexRgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const rgbHex = (rgb) => `#${rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("")}`;
  const vary = (hex, factor, red, blue) => { const c = hexRgb(hex); return rgbHex([c[0] * factor + red, c[1] * factor, c[2] * factor + blue]); };
  const setStep = (number) => root.querySelectorAll(".workflow-steps li").forEach((li) => li.classList.toggle("active", Number(li.dataset.step) <= number));
  const progress = (text, error = false) => { $("studioProgress").textContent = text; $("studioProgress").classList.toggle("error", error); };

  function saveSettings() {
    localStorage.setItem("skinStudioSettings", JSON.stringify({ tone: $("detectedTone").value, shade: chosenShade, lighting: $("lightingPreset").selectedIndex, color: $("lightingColor").value, intensity: $("lightingIntensity").value }));
  }
  function restoreSettings() {
    try {
      const value = JSON.parse(localStorage.getItem("skinStudioSettings") || "{}");
      if (value.tone) $("detectedTone").value = value.tone;
      if (Number.isInteger(value.lighting)) $("lightingPreset").selectedIndex = value.lighting;
      if (value.color) $("lightingColor").value = value.color;
      if (value.intensity) $("lightingIntensity").value = value.intensity;
      if (value.shade) chosenShade = value.shade;
    } catch (_) { /* Ignore invalid local settings; images are never persisted. */ }
  }
  function renderTone() {
    const hex = $("detectedTone").value;
    const rgb = hexRgb(hex);
    $("toneSwatch").style.background = hex;
    $("toneValues").textContent = `${hex.toUpperCase()} · rgb(${rgb.join(", ")})`;
    $("toneResult").hidden = false;
    $("shadeOptions").innerHTML = shades.map(([name, factor, r, b]) => `<button type="button" class="shade-choice ${name === chosenShade ? "active" : ""}" data-name="${name}"><i style="background:${vary(hex, factor, r, b)}"></i><span>${name}</span></button>`).join("");
    $("shadeOptions").querySelectorAll("button").forEach((button) => button.onclick = () => { chosenShade = button.dataset.name; renderTone(); setStep(3); saveSettings(); });
    saveSettings();
  }
  function fileOkay(file) {
    if (!file || !["image/jpeg", "image/png", "image/webp"].includes(file.type)) throw new Error("Choose a JPG, PNG, or WebP image.");
    if (file.size > 18 * 1024 * 1024) throw new Error("Image is larger than the 18 MB limit.");
  }
  function load(file) { return new Promise((resolve, reject) => { const image = new Image(); image.onload = () => { URL.revokeObjectURL(image.src); resolve(image); }; image.onerror = () => reject(new Error("This image could not be decoded.")); image.src = URL.createObjectURL(file); }); }

  async function analyzeReference(file) {
    fileOkay(file); studio.referenceFile = file; progress("Analyzing visible skin regions…");
    const data = new FormData(); data.append("reference", file);
    const response = await fetch("/api/skin/analyze", { method: "POST", body: data });
    const result = await response.json(); if (!response.ok) throw new Error(result.error || "Analysis failed.");
    $("detectedTone").value = result.tone; $("toneLabel").textContent = result.label;
    $("toneConfidence").textContent = result.needs_manual ? "Low confidence — correct the color manually with the picker." : `Detection confidence ${Math.round(result.confidence * 100)}%`;
    renderTone(); setStep(2); progress("Tone estimated. No race, ethnicity, or health attributes are inferred.");
  }

  function maskSnapshot() { studio.history.push(studio.mask.getContext("2d").getImageData(0, 0, studio.mask.width, studio.mask.height)); if (studio.history.length > 20) studio.history.shift(); studio.future = []; }
  function suggestedMask(image) {
    const mask = document.createElement("canvas"); mask.width = image.naturalWidth; mask.height = image.naturalHeight;
    const sample = document.createElement("canvas"); sample.width = image.naturalWidth; sample.height = image.naturalHeight;
    const sctx = sample.getContext("2d", { willReadFrequently: true }); sctx.drawImage(image, 0, 0);
    const pixels = sctx.getImageData(0, 0, sample.width, sample.height); const out = new ImageData(sample.width, sample.height);
    for (let i = 0; i < pixels.data.length; i += 4) {
      const r = pixels.data[i], g = pixels.data[i + 1], b = pixels.data[i + 2], a = pixels.data[i + 3];
      const max = Math.max(r, g, b), min = Math.min(r, g, b), light = (r + g + b) / 3;
      const candidate = a > 20 && light > 155 && light < 251 && max - min < 55;
      out.data[i] = out.data[i + 1] = out.data[i + 2] = candidate ? 255 : 0; out.data[i + 3] = 255;
    }
    mask.getContext("2d").putImageData(out, 0, 0); return mask;
  }
  function drawMaskEditor() {
    const canvas = $("templateCanvas"), ctx = canvas.getContext("2d");
    if (!studio.target) { ctx.clearRect(0, 0, canvas.width, canvas.height); return; }
    canvas.width = studio.target.naturalWidth; canvas.height = studio.target.naturalHeight; ctx.drawImage(studio.target, 0, 0);
    ctx.save(); ctx.globalAlpha = .42; ctx.globalCompositeOperation = "source-over"; ctx.drawImage(studio.mask, 0, 0); ctx.globalCompositeOperation = "source-in"; ctx.fillStyle = "#e42f45"; ctx.fillRect(0, 0, canvas.width, canvas.height); ctx.restore();
  }
  async function loadTarget(file) {
    fileOkay(file); studio.targetFile = file; studio.target = await load(file); studio.mask = suggestedMask(studio.target); studio.history = []; studio.future = []; maskSnapshot(); drawMaskEditor();
    $("beforeImage").src = URL.createObjectURL(file); setStep(6); progress("Suggested mask ready. Paint or erase until only skin areas are red.");
  }
  function canvasPoint(event) { const canvas = $("templateCanvas"), rect = canvas.getBoundingClientRect(); return [(event.clientX - rect.left) * canvas.width / rect.width, (event.clientY - rect.top) * canvas.height / rect.height]; }
  function paint(event) {
    if (!studio.drawing || !studio.mask) return; const [x, y] = canvasPoint(event); const ctx = studio.mask.getContext("2d");
    ctx.fillStyle = studio.tool === "brush" ? "white" : "black"; ctx.beginPath(); ctx.arc(x, y, Number($("maskSize").value) * studio.mask.width / $("templateCanvas").clientWidth / 2, 0, Math.PI * 2); ctx.fill(); drawMaskEditor();
  }
  function maskBlob() { return new Promise((resolve) => studio.mask.toBlob(resolve, "image/png")); }
  async function apply() {
    if (!studio.referenceFile) throw new Error("Upload a reference character first."); if (!studio.targetFile || !studio.mask) throw new Error("Upload an uncolored target character first.");
    const button = $("applySkinAi"); button.disabled = true; $("regenerateSkinAi").disabled = true; progress("AI is generating highlights, midtones, shadows, and protected boundaries…"); setStep(7);
    try {
      const data = new FormData(); data.append("reference", studio.referenceFile); data.append("target", studio.targetFile); data.append("mask", await maskBlob(), "skin-mask.png"); data.append("tone", $("detectedTone").value); data.append("shade", chosenShade); data.append("lighting", $("lightingPreset").value); data.append("lighting_color", $("lightingColor").value); data.append("lighting_intensity", $("lightingIntensity").value);
      const response = await fetch("/api/skin-transfer", { method: "POST", body: data }); const result = await response.json(); if (!response.ok) throw new Error(result.error || "AI generation failed.");
      studio.result = result.image; $("afterImage").src = result.image; $("resultCompare").hidden = false; $("regenerateSkinAi").disabled = false; setStep(8); progress("Generated result ready. Your uploads were processed in memory and were not saved.");
    } finally { button.disabled = false; }
  }
  function download() {
    if (!studio.result) return; const image = new Image(); image.onload = () => { const canvas = document.createElement("canvas"); canvas.width = image.width; canvas.height = image.height; const ctx = canvas.getContext("2d"); if ($("downloadFormat").value === "jpeg") { ctx.fillStyle = "white"; ctx.fillRect(0, 0, canvas.width, canvas.height); } ctx.drawImage(image, 0, 0); const link = document.createElement("a"); link.download = `skin-transfer.${$("downloadFormat").value === "jpeg" ? "jpg" : $("downloadFormat").value}`; link.href = canvas.toDataURL(`image/${$("downloadFormat").value}`, .94); link.click(); }; image.src = studio.result;
  }

  restoreSettings(); renderTone(); $("toneResult").hidden = true; $("lightingValue").textContent = `${$("lightingIntensity").value}%`;
  if ($("openSkinStudio")) $("openSkinStudio").onclick = () => setStudioOpen(true);
  $("closeSkinStudio").onclick = () => setStudioOpen(false);
  fetch("/api/skin-transfer/status").then((r) => r.json()).then((s) => { $("skinAiStatus").textContent = s.configured ? "Free local AI ready" : "Local image model is not ready"; });
  $("skinReferenceUpload").onchange = (e) => analyzeReference(e.target.files[0]).catch((err) => progress(err.message, true));
  $("templateUpload").addEventListener("change", (e) => loadTarget(e.target.files[0]).catch((err) => progress(err.message, true)));
  $("detectedTone").oninput = () => { $("toneLabel").textContent = "Manually corrected"; renderTone(); };
  $("lightingPreset").onchange = () => { $("lightingColor").value = $("lightingPreset").selectedOptions[0].dataset.color; setStep(4); saveSettings(); };
  $("lightingIntensity").oninput = () => { $("lightingValue").textContent = `${$("lightingIntensity").value}%`; saveSettings(); };
  $("lightingColor").oninput = saveSettings;
  $("maskBrush").onclick = () => { studio.tool = "brush"; $("maskBrush").classList.add("active"); $("maskErase").classList.remove("active"); };
  $("maskErase").onclick = () => { studio.tool = "erase"; $("maskErase").classList.add("active"); $("maskBrush").classList.remove("active"); };
  $("templateCanvas").addEventListener("pointerdown", (e) => { studio.drawing = true; e.currentTarget.setPointerCapture(e.pointerId); paint(e); }); $("templateCanvas").addEventListener("pointermove", paint); $("templateCanvas").addEventListener("pointerup", () => { if (studio.drawing) maskSnapshot(); studio.drawing = false; });
  $("maskUndo").onclick = () => { if (studio.history.length < 2) return; studio.future.push(studio.history.pop()); studio.mask.getContext("2d").putImageData(studio.history.at(-1), 0, 0); drawMaskEditor(); };
  $("maskRedo").onclick = () => { const next = studio.future.pop(); if (!next) return; studio.history.push(next); studio.mask.getContext("2d").putImageData(next, 0, 0); drawMaskEditor(); };
  $("maskReset").onclick = () => { if (!studio.target) return; studio.mask = suggestedMask(studio.target); maskSnapshot(); drawMaskEditor(); };
  $("applySkinAi").onclick = () => apply().catch((err) => progress(err.message, true)); $("regenerateSkinAi").onclick = () => apply().catch((err) => progress(err.message, true));
  $("compareSlider").oninput = () => $("afterClip").style.width = `${$("compareSlider").value}%`;
  $("compareSideBySide").onclick = () => $("resultCompare").classList.toggle("side-by-side"); $("downloadSkinResult").onclick = download;
})();
