document.addEventListener('DOMContentLoaded', () => {
    const uploadZone = document.getElementById('uploadZone');
    const fileInput = document.getElementById('fileInput');
    const imagePreview = document.getElementById('imagePreview');
    const resultsSection = document.getElementById('resultsSection');
    const overallScoreGauge = document.getElementById('overallScoreGauge');
    const manualRadioGroups = document.querySelectorAll('.manual-score-group');
    const exportJsonBtn = document.getElementById('exportJsonBtn');
    
    let analysisData = null;

    if (uploadZone) {
        uploadZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            uploadZone.classList.add('drag-over');
        });

        uploadZone.addEventListener('dragleave', () => {
            uploadZone.classList.remove('drag-over');
        });

        uploadZone.addEventListener('drop', (e) => {
            e.preventDefault();
            uploadZone.classList.remove('drag-over');
            if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                handleFile(e.dataTransfer.files[0]);
            }
        });

        uploadZone.addEventListener('click', () => {
            if (fileInput) fileInput.click();
        });
    }

    if (fileInput) {
        fileInput.addEventListener('change', (e) => {
            if (e.target.files && e.target.files.length > 0) {
                handleFile(e.target.files[0]);
            }
        });
    }

    async function handleFile(file) {
        if (!file.type.startsWith('image/')) return;

        // Preview
        const reader = new FileReader();
        reader.onload = (e) => {
            if (imagePreview) {
                imagePreview.src = e.target.result;
                imagePreview.style.display = 'block';
            }
        };
        reader.readAsDataURL(file);

        // Analyze
        const formData = new FormData();
        formData.append('image', file);

        try {
            const response = await fetch('/generator/analyze', {
                method: 'POST',
                body: formData
            });

            if (!response.ok) throw new Error('Analysis failed');
            
            const data = await response.json();
            analysisData = data;
            renderResults(data);
            
            if (resultsSection) resultsSection.style.display = 'block';
            
        } catch (err) {
            console.error(err);
            alert('Error analyzing image: ' + err.message);
        }
    }

    function renderResults(data) {
        if (overallScoreGauge) {
            renderGauge(overallScoreGauge, data.score, 100);
        }
        
        const gradeBadge = document.getElementById('gradeBadge');
        if (gradeBadge) {
            gradeBadge.textContent = data.grade || 'A';
            gradeBadge.style.backgroundColor = data.gradeColor || '#087f7a';
        }
        
        const dimsInfo = document.getElementById('dimensionsInfo');
        if (dimsInfo) dimsInfo.textContent = `${data.width} x ${data.height}`;
        
        const sizeInfo = document.getElementById('fileSizeInfo');
        if (sizeInfo) sizeInfo.textContent = data.size_formatted || `${Math.round(data.size / 1024)} KB`;
        
        const metadataPanel = document.getElementById('metadataPanel');
        if (metadataPanel) {
            metadataPanel.innerHTML = '';
            if (data.metadata) {
                for (const [key, val] of Object.entries(data.metadata)) {
                    metadataPanel.innerHTML += `<div><strong>${key}:</strong> ${val}</div>`;
                }
            } else {
                metadataPanel.innerHTML = '<div>No metadata found</div>';
            }
        }
        
        const watermarkInfo = document.getElementById('watermarkInfo');
        if (watermarkInfo) {
            watermarkInfo.textContent = data.watermarks?.length ? data.watermarks.join(', ') : 'None detected';
        }

        updateManualTotal();
    }

    function renderGauge(element, score, maxScore) {
        const percentage = score / maxScore;
        const radius = 54;
        const circumference = 2 * Math.PI * radius;
        const dashOffset = circumference * (1 - percentage);
        const color = score >= maxScore * 0.8 ? '#087f7a' : score >= maxScore * 0.6 ? '#c59649' : '#bd5b47';
        
        element.innerHTML = `
            <svg viewBox="0 0 120 120" class="score-gauge-svg">
                <circle cx="60" cy="60" r="${radius}" fill="none" stroke="var(--line)" stroke-width="12"></circle>
                <circle cx="60" cy="60" r="${radius}" fill="none" stroke="${color}" stroke-width="12" 
                    stroke-dasharray="${circumference}" stroke-dashoffset="${circumference}" 
                    stroke-linecap="round" transform="rotate(-90 60 60)">
                    <animate attributeName="stroke-dashoffset" from="${circumference}" to="${dashOffset}" dur="1s" fill="freeze" />
                </circle>
                <text x="60" y="65" text-anchor="middle" font-size="24" font-weight="bold" fill="var(--ink)">${Math.round(score)}</text>
            </svg>
        `;
    }

    manualRadioGroups.forEach(group => {
        const radios = group.querySelectorAll('input[type="radio"]');
        radios.forEach(radio => {
            radio.addEventListener('change', updateManualTotal);
        });
    });

    function updateManualTotal() {
        let total = 0;
        manualRadioGroups.forEach(group => {
            const checked = group.querySelector('input[type="radio"]:checked');
            if (checked) {
                total += parseInt(checked.value, 10);
            }
        });
        
        const manualTotalDisplay = document.getElementById('manualTotalDisplay');
        if (manualTotalDisplay) {
            manualTotalDisplay.textContent = total;
        }
        
        if (analysisData) {
            const overallTotal = document.getElementById('overallTotalDisplay');
            if (overallTotal) {
                overallTotal.textContent = (analysisData.score || 0) + total;
            }
        }
    }

    if (exportJsonBtn) {
        exportJsonBtn.addEventListener('click', () => {
            if (!analysisData) return;
            
            const manualScores = {};
            manualRadioGroups.forEach(group => {
                const checked = group.querySelector('input[type="radio"]:checked');
                if (checked) {
                    manualScores[group.dataset.criteria] = parseInt(checked.value, 10);
                }
            });

            const exportData = {
                automatedAnalysis: analysisData,
                manualScores: manualScores,
                timestamp: new Date().toISOString()
            };

            const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(exportData, null, 2));
            const dlAnchorElem = document.createElement('a');
            dlAnchorElem.setAttribute("href", dataStr);
            dlAnchorElem.setAttribute("download", `analysis_${Date.now()}.json`);
            dlAnchorElem.click();
        });
    }
});
