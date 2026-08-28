document.addEventListener('DOMContentLoaded', () => {
    let state = {
        currentStep: 1,
        answers: {}
    };

    const steps = document.querySelectorAll('.wizard-step');
    const stepDots = document.querySelectorAll('.step-dot');
    const backBtn = document.getElementById('backBtn');
    const nextBtn = document.getElementById('nextBtn');
    const wizardSection = document.getElementById('wizardSection');
    const resultsSection = document.getElementById('resultsSection');
    const startOverBtn = document.getElementById('startOverBtn');
    const answerBtns = document.querySelectorAll('.answer-btn');

    function updateView() {
        // Handle visibility of steps
        steps.forEach(step => {
            if (parseInt(step.dataset.step, 10) === state.currentStep) {
                step.classList.add('active');
            } else {
                step.classList.remove('active');
            }
        });

        // Update dots
        stepDots.forEach(dot => {
            const dotStep = parseInt(dot.dataset.step, 10);
            if (dotStep < state.currentStep) {
                dot.classList.add('completed');
                dot.classList.remove('active');
            } else if (dotStep === state.currentStep) {
                dot.classList.add('active');
                dot.classList.remove('completed');
            } else {
                dot.classList.remove('active', 'completed');
            }
        });

        // Update buttons
        if (backBtn) {
            backBtn.style.display = state.currentStep > 1 ? 'inline-block' : 'none';
        }
        if (nextBtn) {
            const hasAnswer = !!state.answers[state.currentStep];
            nextBtn.disabled = !hasAnswer;
        }
    }

    answerBtns.forEach(btn => {
        btn.addEventListener('click', (e) => {
            const stepEl = btn.closest('.wizard-step');
            const stepNum = parseInt(stepEl.dataset.step, 10);
            
            // visually select
            const siblings = stepEl.querySelectorAll('.answer-btn');
            siblings.forEach(s => s.classList.remove('selected'));
            btn.classList.add('selected');

            state.answers[stepNum] = btn.dataset.value;

            // Conditional logic for GPU
            if (stepNum === 1 && btn.dataset.value === 'no') {
                state.currentStep = 3;
            } else {
                state.currentStep++;
            }

            if (state.currentStep > steps.length) {
                submitAnswers();
            } else {
                updateView();
            }
        });
    });

    if (backBtn) {
        backBtn.addEventListener('click', () => {
            if (state.currentStep === 3 && state.answers[1] === 'no') {
                state.currentStep = 1;
            } else if (state.currentStep > 1) {
                state.currentStep--;
            }
            updateView();
        });
    }

    if (nextBtn) {
        nextBtn.addEventListener('click', () => {
            if (state.answers[state.currentStep]) {
                if (state.currentStep === 1 && state.answers[1] === 'no') {
                    state.currentStep = 3;
                } else {
                    state.currentStep++;
                }
                
                if (state.currentStep > steps.length) {
                    submitAnswers();
                } else {
                    updateView();
                }
            }
        });
    }

    if (startOverBtn) {
        startOverBtn.addEventListener('click', () => {
            state = { currentStep: 1, answers: {} };
            answerBtns.forEach(b => b.classList.remove('selected'));
            if (wizardSection) wizardSection.style.display = 'block';
            if (resultsSection) resultsSection.style.display = 'none';
            updateView();
        });
    }

    async function submitAnswers() {
        try {
            const response = await fetch('/generator/advisor', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(state.answers)
            });

            if (response.ok) {
                const data = await response.json();
                renderResults(data);
                if (wizardSection) wizardSection.style.display = 'none';
                if (resultsSection) resultsSection.style.display = 'block';
            }
        } catch (err) {
            console.error("Failed to submit advisor answers", err);
        }
    }

    function renderResults(data) {
        const primaryCard = document.getElementById('primaryToolCard');
        const backupCard = document.getElementById('backupToolCard');
        const reasonText = document.getElementById('reasonText');
        const macosNote = document.getElementById('macosNote');
        const comparisonTableContainer = document.getElementById('comparisonTableContainer');

        if (primaryCard && data.primary) {
            primaryCard.innerHTML = `<h3>${data.primary.name}</h3><p>${data.primary.description}</p>`;
        }
        if (backupCard && data.backup) {
            backupCard.innerHTML = `<h3>${data.backup.name}</h3><p>${data.backup.description}</p>`;
        }
        if (reasonText && data.reason) {
            reasonText.textContent = data.reason;
        }
        if (macosNote) {
            macosNote.style.display = data.showMacosNote ? 'block' : 'none';
        }
        
        if (comparisonTableContainer && data.all_tools) {
            let tableHTML = `<table class="comparison-table">
                <thead>
                    <tr>
                        <th>Tool</th>
                        <th>Type</th>
                        <th>Cost</th>
                        <th>Ease of Use</th>
                    </tr>
                </thead>
                <tbody>`;
            data.all_tools.forEach(tool => {
                tableHTML += `
                    <tr>
                        <td>${tool.name}</td>
                        <td>${tool.type}</td>
                        <td>${tool.cost}</td>
                        <td>${tool.ease}</td>
                    </tr>
                `;
            });
            tableHTML += `</tbody></table>`;
            comparisonTableContainer.innerHTML = tableHTML;
        }
    }

    updateView();
});
