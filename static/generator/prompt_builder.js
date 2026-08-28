document.addEventListener('DOMContentLoaded', () => {
    // Selectors
    const promptPreview = document.getElementById('promptPreview');
    const negativePreview = document.getElementById('negativePreview');
    const copyPromptBtn = document.getElementById('copyPromptBtn');
    const sendToGenerateBtn = document.getElementById('sendToGenerateBtn');
    
    const subjectInput = document.getElementById('subjectInput');
    const settingInput = document.getElementById('settingInput');
    const moodInput = document.getElementById('moodInput');
    
    // Groups of cards
    const cardGroups = {
        medium: document.querySelectorAll('.card-medium'),
        shot: document.querySelectorAll('.card-shot'),
        lighting: document.querySelectorAll('.card-lighting'),
        camera: document.querySelectorAll('.card-camera'),
        style: document.querySelectorAll('.chip-style')
    };

    // Accordions
    const accordionHeaders = document.querySelectorAll('.accordion-header');
    accordionHeaders.forEach(header => {
        header.addEventListener('click', () => {
            header.parentElement.classList.toggle('accordion-open');
        });
    });

    // Card selection handlers
    function setupSingleSelectGroup(cards) {
        cards.forEach(card => {
            card.addEventListener('click', () => {
                cards.forEach(c => c.classList.remove('selected'));
                card.classList.add('selected');
                assemblePrompt();
            });
        });
    }

    setupSingleSelectGroup(cardGroups.medium);
    setupSingleSelectGroup(cardGroups.shot);
    setupSingleSelectGroup(cardGroups.lighting);
    setupSingleSelectGroup(cardGroups.camera);

    // Multi-select for styles
    cardGroups.style.forEach(chip => {
        chip.addEventListener('click', () => {
            chip.classList.toggle('active');
            assemblePrompt();
        });
    });

    // Inputs
    [subjectInput, settingInput, moodInput].forEach(input => {
        if (input) {
            input.addEventListener('input', assemblePrompt);
        }
    });

    function getSelectedText(cards, activeClass = 'selected') {
        const selected = Array.from(cards).find(c => c.classList.contains(activeClass));
        return selected ? selected.dataset.promptText || selected.textContent.trim() : '';
    }

    function assemblePrompt() {
        const parts = [];
        
        const medium = getSelectedText(cardGroups.medium);
        if (medium) parts.push(medium);
        
        const shot = getSelectedText(cardGroups.shot);
        if (shot) parts.push(shot);
        
        if (subjectInput && subjectInput.value.trim()) parts.push(subjectInput.value.trim());
        if (settingInput && settingInput.value.trim()) parts.push(settingInput.value.trim());
        
        const lighting = getSelectedText(cardGroups.lighting);
        if (lighting) parts.push(lighting);
        
        const camera = getSelectedText(cardGroups.camera);
        if (camera) parts.push(camera);
        
        const activeStyles = Array.from(cardGroups.style).filter(c => c.classList.contains('active'));
        const styleTexts = activeStyles.map(c => c.dataset.promptText || c.textContent.trim());
        if (styleTexts.length) parts.push(...styleTexts);
        
        if (moodInput && moodInput.value.trim()) parts.push(moodInput.value.trim());
        
        const assembledPrompt = parts.join(', ');
        if (promptPreview) promptPreview.textContent = assembledPrompt;
        
        const negativeParts = activeStyles
            .map(c => c.dataset.negativeText)
            .filter(t => t);
        const assembledNegative = negativeParts.join(', ');
        if (negativePreview) negativePreview.textContent = assembledNegative;
        
        return { prompt: assembledPrompt, negative: assembledNegative };
    }

    if (copyPromptBtn) {
        copyPromptBtn.addEventListener('click', () => {
            const { prompt } = assemblePrompt();
            if (prompt) {
                navigator.clipboard.writeText(prompt).then(() => {
                    const originalText = copyPromptBtn.textContent;
                    copyPromptBtn.textContent = 'Copied!';
                    setTimeout(() => copyPromptBtn.textContent = originalText, 2000);
                });
            }
        });
    }

    if (sendToGenerateBtn) {
        sendToGenerateBtn.addEventListener('click', () => {
            const { prompt, negative } = assemblePrompt();
            const params = new URLSearchParams();
            if (prompt) params.append('prompt', prompt);
            if (negative) params.append('negative', negative);
            window.location.href = `/generator/generate?${params.toString()}`;
        });
    }

    // Initial assembly
    assemblePrompt();
});
