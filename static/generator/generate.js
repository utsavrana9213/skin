document.addEventListener('DOMContentLoaded', () => {
    const apiTokenInput = document.getElementById('apiTokenInput');
    const toggleTokenBtn = document.getElementById('toggleTokenBtn');
    const randomSeedCheckbox = document.getElementById('randomSeedCheckbox');
    const seedInput = document.getElementById('seedInput');
    const generateBtn = document.getElementById('generateBtn');
    const promptInput = document.getElementById('promptInput');
    const negativeInput = document.getElementById('negativeInput');
    const widthInput = document.getElementById('widthInput');
    const heightInput = document.getElementById('heightInput');
    
    const loadingState = document.getElementById('loadingState');
    const resultArea = document.getElementById('resultArea');
    const resultImage = document.getElementById('resultImage');
    const errorState = document.getElementById('errorState');
    const downloadBtn = document.getElementById('downloadBtn');
    const copyPromptPlatformBtns = document.querySelectorAll('.copy-prompt-btn');

    // Load API token
    const savedToken = localStorage.getItem('hf_api_token');
    if (savedToken && apiTokenInput) {
        apiTokenInput.value = savedToken;
    }

    if (apiTokenInput) {
        apiTokenInput.addEventListener('input', (e) => {
            localStorage.setItem('hf_api_token', e.target.value);
        });
    }

    if (toggleTokenBtn && apiTokenInput) {
        toggleTokenBtn.addEventListener('click', () => {
            if (apiTokenInput.type === 'password') {
                apiTokenInput.type = 'text';
                toggleTokenBtn.textContent = 'Hide';
            } else {
                apiTokenInput.type = 'password';
                toggleTokenBtn.textContent = 'Show';
            }
        });
    }

    if (randomSeedCheckbox && seedInput) {
        randomSeedCheckbox.addEventListener('change', (e) => {
            if (e.target.checked) {
                seedInput.value = '';
                seedInput.disabled = true;
            } else {
                seedInput.disabled = false;
            }
        });
    }

    if (generateBtn) {
        generateBtn.addEventListener('click', async () => {
            const prompt = promptInput?.value || '';
            const negative = negativeInput?.value || '';
            const width = widthInput?.value || 512;
            const height = heightInput?.value || 512;
            const seed = randomSeedCheckbox?.checked ? -1 : (seedInput?.value || -1);
            const apiToken = apiTokenInput?.value || '';

            if (loadingState) loadingState.style.display = 'flex';
            if (resultArea) resultArea.style.display = 'none';
            if (errorState) errorState.style.display = 'none';
            if (downloadBtn) downloadBtn.disabled = true;

            try {
                const response = await fetch('/generator/generate', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        prompt,
                        negative_prompt: negative,
                        width: parseInt(width),
                        height: parseInt(height),
                        seed: parseInt(seed),
                        api_token: apiToken
                    })
                });

                const data = await response.json();

                if (!response.ok) {
                    throw new Error(data.error || 'Failed to generate image');
                }

                if (resultImage) {
                    resultImage.src = `data:image/jpeg;base64,${data.image}`;
                    if (resultArea) resultArea.style.display = 'block';
                    if (downloadBtn) {
                        downloadBtn.disabled = false;
                        downloadBtn.dataset.image = data.image;
                    }
                }
            } catch (err) {
                if (errorState) {
                    errorState.textContent = err.message;
                    errorState.style.display = 'block';
                }
            } finally {
                if (loadingState) loadingState.style.display = 'none';
            }
        });
    }

    if (downloadBtn) {
        downloadBtn.addEventListener('click', () => {
            const imageData = downloadBtn.dataset.image;
            if (imageData) {
                const link = document.createElement('a');
                link.href = `data:image/jpeg;base64,${imageData}`;
                link.download = `generated_${Date.now()}.jpg`;
                link.click();
            }
        });
    }

    copyPromptPlatformBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const prompt = promptInput?.value || '';
            if (prompt) {
                navigator.clipboard.writeText(prompt).then(() => {
                    const originalText = btn.textContent;
                    btn.textContent = 'Copied!';
                    setTimeout(() => btn.textContent = originalText, 2000);
                });
            }
        });
    });
});
