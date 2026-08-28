document.addEventListener('DOMContentLoaded', () => {
    const uploadRefZone = document.getElementById('uploadRefZone');
    const uploadGenZone = document.getElementById('uploadGenZone');
    const fileRefInput = document.getElementById('fileRefInput');
    const fileGenInput = document.getElementById('fileGenInput');
    const previewRef = document.getElementById('previewRef');
    const previewGen = document.getElementById('previewGen');
    
    const comparisonViewer = document.getElementById('comparisonViewer');
    const autoScoresContainer = document.getElementById('autoScoresContainer');
    
    const sliderContainer = document.getElementById('sliderContainer');
    const sliderDivider = document.getElementById('sliderDivider');
    const sliderImgAfter = document.getElementById('sliderImgAfter');
    
    const manualRadios = document.querySelectorAll('.manual-criterion-radio');
    const manualTotalDisplay = document.getElementById('manualTotalDisplay');
    const verdictDisplay = document.getElementById('verdictDisplay');
    const exportDataBtn = document.getElementById('exportDataBtn');
    
    let state = {
        refFile: null,
        genFile: null,
        autoScores: null
    };

    function setupUpload(zone, input, previewElement, stateKey) {
        if (!zone || !input) return;

        zone.addEventListener('dragover', (e) => {
            e.preventDefault();
            zone.classList.add('drag-over');
        });

        zone.addEventListener('dragleave', () => {
            zone.classList.remove('drag-over');
        });

        zone.addEventListener('drop', (e) => {
            e.preventDefault();
            zone.classList.remove('drag-over');
            if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                handleFile(e.dataTransfer.files[0], previewElement, stateKey);
            }
        });

        zone.addEventListener('click', () => {
            input.click();
        });

        input.addEventListener('change', (e) => {
            if (e.target.files && e.target.files.length > 0) {
                handleFile(e.target.files[0], previewElement, stateKey);
            }
        });
    }

    setupUpload(uploadRefZone, fileRefInput, previewRef, 'refFile');
    setupUpload(uploadGenZone, fileGenInput, previewGen, 'genFile');

    function handleFile(file, previewElement, stateKey) {
        if (!file.type.startsWith('image/')) return;
        state[stateKey] = file;

        const reader = new FileReader();
        reader.onload = (e) => {
            if (previewElement) {
                previewElement.src = e.target.result;
                previewElement.style.display = 'block';
            }
            checkBothUploaded();
        };
        reader.readAsDataURL(file);
    }

    async function checkBothUploaded() {
        if (state.refFile && state.genFile) {
            if (comparisonViewer) comparisonViewer.style.display = 'block';
            
            // Set up slider images
            const refReader = new FileReader();
            const genReader = new FileReader();
            
            const sliderImgBefore = document.getElementById('sliderImgBefore');
            if (sliderImgBefore && sliderImgAfter) {
                refReader.onload = (e) => sliderImgBefore.src = e.target.result;
                genReader.onload = (e) => sliderImgAfter.src = e.target.result;
                refReader.readAsDataURL(state.refFile);
                genReader.readAsDataURL(state.genFile);
            }

            // POST to analyze
            const formData = new FormData();
            formData.append('reference', state.refFile);
            formData.append('generated', state.genFile);

            try {
                const response = await fetch('/generator/compare', {
                    method: 'POST',
                    body: formData
                });
                
                if (response.ok) {
                    const data = await response.json();
                    state.autoScores = data;
                    renderAutoScores(data);
                }
            } catch (err) {
                console.error("Comparison analysis failed", err);
            }
        }
    }

    function renderAutoScores(data) {
        if (autoScoresContainer) {
            autoScoresContainer.innerHTML = `
                <div class="score-item">SSIM: ${data.ssim || 'N/A'}</div>
                <div class="score-item">Color Diff: ${data.color_diff || 'N/A'}</div>
                <div class="score-item">Res Match: ${data.resolution_match || 'N/A'}</div>
            `;
        }
    }

    // Slider Logic
    if (sliderContainer && sliderDivider && sliderImgAfter) {
        let isDragging = false;
        
        sliderDivider.addEventListener('pointerdown', () => {
            isDragging = true;
        });

        window.addEventListener('pointerup', () => {
            isDragging = false;
        });

        sliderContainer.addEventListener('pointermove', (e) => {
            if (!isDragging) return;
            
            const rect = sliderContainer.getBoundingClientRect();
            let x = Math.max(0, Math.min(e.clientX - rect.left, rect.width));
            let percentage = (x / rect.width) * 100;
            
            sliderDivider.style.left = `${percentage}%`;
            sliderImgAfter.style.clipPath = `inset(0 0 0 ${percentage}%)`;
        });
    }

    // Manual Scoring
    manualRadios.forEach(radio => {
        radio.addEventListener('change', calculateVerdict);
    });

    function calculateVerdict() {
        let total = 0;
        const groups = document.querySelectorAll('.manual-score-group');
        groups.forEach(group => {
            const checked = group.querySelector('input[type="radio"]:checked');
            if (checked) {
                total += parseInt(checked.value, 10);
            }
        });

        if (manualTotalDisplay) manualTotalDisplay.textContent = total;

        if (verdictDisplay) {
            if (total >= 40) {
                verdictDisplay.textContent = "Production Quality";
                verdictDisplay.style.color = "var(--accent)";
            } else if (total >= 30) {
                verdictDisplay.textContent = "Draft Quality";
                verdictDisplay.style.color = "var(--gold)";
            } else if (total >= 25) {
                verdictDisplay.textContent = "Needs Improvement";
                verdictDisplay.style.color = "var(--gold)";
            } else {
                verdictDisplay.textContent = "Below Standard";
                verdictDisplay.style.color = "var(--coral)";
            }
        }
    }

    // Export
    if (exportDataBtn) {
        exportDataBtn.addEventListener('click', () => {
            const manualScores = {};
            const groups = document.querySelectorAll('.manual-score-group');
            groups.forEach(group => {
                const checked = group.querySelector('input[type="radio"]:checked');
                if (checked) {
                    manualScores[group.dataset.criteria] = parseInt(checked.value, 10);
                }
            });

            const exportData = {
                autoScores: state.autoScores,
                manualScores: manualScores,
                totalVerdict: verdictDisplay?.textContent || '',
                timestamp: new Date().toISOString()
            };

            const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(exportData, null, 2));
            const dlAnchorElem = document.createElement('a');
            dlAnchorElem.setAttribute("href", dataStr);
            dlAnchorElem.setAttribute("download", `comparison_${Date.now()}.json`);
            dlAnchorElem.click();
        });
    }
});
