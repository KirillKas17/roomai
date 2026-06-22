import { store } from './state.js';

const SURFACE_PRESETS = {
    wall: [
        { name: "concrete", label: "Бетон (Лофт)", prompt: "minimalist raw grey concrete wall, industrial concrete texture", img: "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?w=150&h=150&fit=crop" },
        { name: "wood_panels", label: "Дерево", prompt: "luxury vertical warm wooden wall panels, oak finish", img: "https://images.unsplash.com/photo-1533090161767-e6ffed986c88?w=150&h=150&fit=crop" },
        { name: "marble", label: "Мрамор", prompt: "polished calacatta marble wall, luxury white marble slabs", img: "https://images.unsplash.com/photo-1618221195710-dd6b41faaea6?w=150&h=150&fit=crop" },
        { name: "plaster", label: "Штукатурка", prompt: "soft textured beige plaster wall, warm stucco finish", img: "https://images.unsplash.com/photo-1615529182904-14819c35db37?w=150&h=150&fit=crop" }
    ],
    floor: [
        { name: "light_wood", label: "Светлый пол", prompt: "light oak wooden parquet flooring, clean modern floor texture", img: "https://images.unsplash.com/photo-1581858726788-75bc0f6a952d?w=150&h=150&fit=crop" },
        { name: "dark_wood", label: "Тёмный пол", prompt: "dark walnut wooden parquet flooring, rich brown floor planks", img: "https://images.unsplash.com/photo-1541123437800-1bb1317badc2?w=150&h=150&fit=crop" },
        { name: "stone", label: "Камень", prompt: "grey natural stone floor tiles, premium stone tile flooring", img: "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=150&h=150&fit=crop" },
        { name: "carpet", label: "Ковролин", prompt: "soft plush cream carpet flooring, cozy clean carpet texture", img: "https://images.unsplash.com/photo-1600121848594-d8644e57abab?w=150&h=150&fit=crop" }
    ],
    ceiling: [
        { name: "white_paint", label: "Белая краска", prompt: "clean white painted ceiling, flat white ceiling finish", img: "https://images.unsplash.com/photo-1513694203232-719a280e022f?w=150&h=150&fit=crop" },
        { name: "wood_panels", label: "Дерево", prompt: "warm wood panel ceiling, natural pine wood planks on ceiling", img: "https://images.unsplash.com/photo-1533090161767-e6ffed986c88?w=150&h=150&fit=crop" },
        { name: "concrete", label: "Бетон", prompt: "raw exposed concrete ceiling, industrial loft style ceiling", img: "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?w=150&h=150&fit=crop" }
    ]
};

function getObjectSuggestionChips(label) {
    const chipsMap = {
        sofa: ["🛋 Современный кожаный диван", "🛋 Светлый текстильный диван", "🛋 Минималистичный диван"],
        chair: ["🪑 Дизайнерское кресло", "🪑 Минималистичный стул", "🪑 Деревянный стул"],
        table: ["🪵 Стол из светлого дуба", "🪨 Журнальный столик из мрамора", "🪵 Минималистичный стол"],
        bed: ["🛏 Современная кровать", "🛏 Деревянная кровать", "🛏 Кровать в стиле Japandi"],
        rug: ["🧶 Пушистый ковер", "🧶 Ковер с геометрическим узором", "🧶 Однотонный ковер"],
        window: ["🖼 Легкий тюль", "🖼 Плотные темные шторы", "🖼 Римские шторы"],
        plant: ["🪴 Крупное комнатное растение", "🪴 Набор маленьких суккулентов", "🪴 Зеленый фикус"]
    };
    return chipsMap[label.toLowerCase()] || ["🪄 Заменить на новое", "🎨 Перекрасить", "✨ Обновить стиль"];
}

/**
 * Handles communication between UI elements and the state store.
 */
export function initUIBindings(editor) {
    const promptInput = document.getElementById('prompt-input');
    const styleCards = document.querySelectorAll('.style-card');
    const quickActionBtns = document.querySelectorAll('.quick-action-btn');
    const advancedToggle = document.getElementById('advanced-toggle');
    const debugModeToggle = document.getElementById('debug-mode-toggle');
    const preserveToggle = document.getElementById('preserve-geometry');
    const smartChipsContainer = document.getElementById('smart-chips-container');

    // Intensity toggle buttons
    const intensityBtns = document.querySelectorAll('#intensity-toggle-group .toggle-btn');

    // Reference uploads
    const refFileInput = document.getElementById('ref-file-input');
    const refDropZone = document.getElementById('ref-drop-zone');
    const btnClearRef = document.getElementById('btn-clear-ref');
    const galleryItems = document.querySelectorAll('#inspiration-gallery .gallery-item');

    // Surface selection pills
    const surfacePills = document.querySelectorAll('.surface-pill');

    // Mode transitions
    const btnFlowRedesign = document.getElementById('btn-flow-redesign');
    const btnFlowObject = document.getElementById('btn-flow-object');
    const btnBackToFlows = document.getElementById('btn-back-to-flows');
    const backToEditorBtn = document.getElementById('back-to-editor-btn');

    // Prompt vs Style Presets switcher
    const toggleOptPrompt = document.getElementById('toggle-opt-prompt');
    const toggleOptStyle = document.getElementById('toggle-opt-style');
    const promptModeContainer = document.getElementById('prompt-mode-container');
    const styleModeContainer = document.getElementById('style-mode-container');

    toggleOptPrompt?.addEventListener('click', (e) => {
        e?.preventDefault();
        toggleOptPrompt.classList.add('active');
        toggleOptStyle?.classList.remove('active');
        if (promptModeContainer) promptModeContainer.style.display = 'block';
        if (styleModeContainer) styleModeContainer.style.display = 'none';

        // Clear style when switching to prompt mode
        store.setState({ style: null });
        console.log("Switched to prompt mode. Style cleared.");
    });

    toggleOptStyle?.addEventListener('click', (e) => {
        e?.preventDefault();
        toggleOptStyle.classList.add('active');
        toggleOptPrompt?.classList.remove('active');
        if (promptModeContainer) promptModeContainer.style.display = 'none';
        if (styleModeContainer) styleModeContainer.style.display = 'block';

        // Clear prompt when switching to style mode
        store.setState({ prompt: "" });
        if (promptInput) promptInput.value = "";
        console.log("Switched to preset style mode. Prompt cleared.");
    });

    const toggleRefBtn = document.getElementById('toggle-ref-btn');
    const referenceContainer = document.getElementById('reference-container');

    toggleRefBtn?.addEventListener('click', (e) => {
        e?.preventDefault();
        const isOpen = referenceContainer.style.display === 'block';
        referenceContainer.style.display = isOpen ? 'none' : 'block';
        toggleRefBtn.classList.toggle('active', !isOpen);
    });

    // 1. Conversation Mode Input
    promptInput?.addEventListener('input', (e) => {
        store.setState({ prompt: e.target.value });
    });

    // 2. Style Selection Cards
    styleCards.forEach(card => {
        card.addEventListener('click', () => {
            styleCards.forEach(c => c.classList.remove('active'));
            card.classList.add('active');
            const selectedStyle = card.dataset.style;
            store.setState({ style: selectedStyle });
            console.log("Active style preset:", selectedStyle);
        });
    });

    // 3. Intensity Selectors
    intensityBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            intensityBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const strength = parseFloat(btn.dataset.strength);
            store.setState({ strength: strength });
            console.log("Selected strength intensity:", strength);
        });
    });

    // 4. Reference Image File Upload & URL
    const refUrlInput = document.getElementById('ref-url-input');
    refUrlInput?.addEventListener('change', async () => {
        const url = refUrlInput.value.trim();
        if (url) {
            await uploadReferenceUrl(url);
        }
    });

    refFileInput?.addEventListener('change', async (e) => {
        const file = e.target.files[0];
        if (file) {
            await uploadReferenceFile(file);
        }
    });

    // Reference drag and drop
    if (refDropZone) {
        refDropZone.addEventListener('click', () => refFileInput.click());

        ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
            refDropZone.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
            }, false);
        });

        refDropZone.addEventListener('drop', async (e) => {
            const dt = e.dataTransfer;
            const files = dt.files;
            if (files.length > 0) {
                await uploadReferenceFile(files[0]);
            }
        }, false);
    }

    btnClearRef?.addEventListener('click', (e) => {
        e.stopPropagation();
        store.setState({ reference_image_path: null });
        document.getElementById('ref-preview-container').style.display = 'none';
        if (refDropZone) refDropZone.style.display = 'block';
        if (refFileInput) refFileInput.value = '';
        if (refUrlInput) refUrlInput.value = '';
        galleryItems.forEach(item => item.classList.remove('active'));
        console.log("Cleared reference image");
    });

    // Inspiration Gallery Items
    galleryItems.forEach(item => {
        item.addEventListener('click', () => {
            galleryItems.forEach(i => i.classList.remove('active'));
            item.classList.add('active');
            const url = item.dataset.refUrl;
            store.setState({ reference_image_path: url });

            // Show preview
            const previewContainer = document.getElementById('ref-preview-container');
            const previewThumb = document.getElementById('ref-preview-thumb');
            const previewName = document.getElementById('ref-preview-name');

            previewThumb.src = item.querySelector('img').src;
            previewName.innerText = "Вдохновение";
            previewContainer.style.display = 'flex';
            refDropZone.style.display = 'none';
            console.log("Selected inspiration gallery item:", url);
        });
    });

    // 5. Flow Mode Selection
    btnFlowRedesign?.addEventListener('click', () => {
        enterRedesignMode(editor);
    });

    btnFlowObject?.addEventListener('click', () => {
        enterObjectMode(editor);
    });

    btnBackToFlows?.addEventListener('click', () => {
        exitToFlowSelection();
    });

    backToEditorBtn?.addEventListener('click', () => {
        document.getElementById('result-section').style.display = 'none';
        document.getElementById('editor-section').style.display = 'block';
        window.scrollTo({ top: 0, behavior: 'smooth' });
    });

    surfacePills.forEach(pill => {
        pill.addEventListener('click', async () => {
            surfacePills.forEach(p => p.classList.remove('active'));
            pill.classList.add('active');
            const surfaceType = pill.dataset.surface;
            console.log("Selected surface type pill:", surfaceType);
            await triggerSurfaceSelection(surfaceType, editor);
        });
    });

    // 7. Object Interaction Floating Quick Action Buttons
    quickActionBtns.forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            const intent = btn.dataset.intent;
            document.getElementById('quick-actions').style.display = 'none';

            const objLabel = store.state.selected_object?.label || "object";
            console.log(`Action trigger: ${intent} for ${objLabel}`);

            if (intent === 'remove_object') {
                store.setState({
                    intent: 'remove_object',
                    prompt: `empty space, clean floor, clean wall, matching background`
                });
                // Auto trigger run
                document.getElementById('run-task-btn').click();
            } else if (intent === 'recolor_object') {
                store.setState({ intent: 'recolor_object' });
                // Prompt user
                if (promptInput) {
                    promptInput.placeholder = `Какого цвета сделать ${objLabel}? Например: синий, бирюзовый...`;
                    promptInput.value = "";
                    promptInput.focus();
                }
                updateSmartChips(getObjectSuggestionChips(objLabel));
            } else if (intent === 'replace_object') {
                store.setState({ intent: 'replace_object' });
                if (promptInput) {
                    promptInput.placeholder = `На что заменить ${objLabel}? Например: деревянный современный столик...`;
                    promptInput.value = "";
                    promptInput.focus();
                }
                updateSmartChips(getObjectSuggestionChips(objLabel));
            }
        });
    });

    // 8. Smart Suggestions Update Helper
    window.updateSmartChips = (chips) => {
        if (!smartChipsContainer) return;
        smartChipsContainer.innerHTML = '';
        chips.forEach(text => {
            const chip = document.createElement('div');
            chip.className = 'suggestion-chip';
            chip.innerText = text;
            chip.onclick = () => {
                // Remove emoji prefix
                const cleanText = text.replace(/[\u{1F300}-\u{1F9FF}]|[\u{2600}-\u{26FF}]/gu, '').trim();
                const current = promptInput.value.trim();
                promptInput.value = current ? `${current}, ${cleanText.toLowerCase()}` : cleanText;
                store.setState({ prompt: promptInput.value });
            };
            smartChipsContainer.appendChild(chip);
        });
    };

    // Session Undo Button Binding
    const btnSessionUndo = document.getElementById('btn-session-undo');
    btnSessionUndo?.addEventListener('click', async () => {
        const state = store.state;
        if (!state.session_id) return;

        console.log("Reverting last action in session:", state.session_id);
        const indicator = document.getElementById('status-indicator');
        if (indicator) {
            indicator.style.display = 'flex';
            document.getElementById('stage-text').innerText = 'ИИ отменяет действие...';
        }

        try {
            const response = await fetch(`/api/v1/sessions/${state.session_id}/undo`, {
                method: 'POST'
            });
            if (response.ok) {
                const updatedSession = await response.json();
                console.log("Undo success. Session state:", updatedSession);

                // Remove last click from local state
                const clicks = [...(store.state.session_clicks || [])];
                if (clicks.length > 0) {
                    clicks.pop();
                    store.setState({ session_clicks: clicks });
                }

                if (clicks.length > 0) {
                    // Re-request mask with remaining clicks
                    const clickResp = await fetch(`/api/v1/sessions/${state.session_id}/click`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            image_path: state.image_path,
                            clicks: clicks
                        })
                    });
                    if (clickResp.ok) {
                        const clickData = await clickResp.json();
                        if (clickData.mask_path) {
                            await editor.setMask(clickData.mask_path);
                        }
                        if (clickData.svg_path) {
                            editor.setSvgPath(clickData.svg_path);
                        } else {
                            editor.setSvgPath(null);
                        }
                    }
                } else {
                    // No clicks left, clear canvas mask and menus
                    editor.clearMask();
                    store.setState({ selected_object: null });
                    document.getElementById('quick-actions').style.display = 'none';
                    document.getElementById('surface-presets-card').style.display = 'none';
                    if (btnSessionUndo) btnSessionUndo.style.display = 'none';
                }
            }
        } catch (err) {
            console.error("Session undo failed:", err);
        } finally {
            if (indicator) indicator.style.display = 'none';
        }
    });

    // 9. Advanced Mode & Debug
    advancedToggle?.addEventListener('click', () => {
        const tools = document.getElementById('advanced-tools');
        tools.style.display = tools.style.display === 'block' ? 'none' : 'block';
    });

    debugModeToggle?.addEventListener('click', () => {
        const newMode = !store.state.debug_mode;
        store.setState({ debug_mode: newMode });
        debugModeToggle.innerText = newMode ? 'Developer Mode: ON' : 'Developer Mode';
    });

    preserveToggle?.addEventListener('change', (e) => store.setState({ preserve_geometry: e.target.checked }));

    // Interactive SAM Canvas click
    editor.onSAMClick = async (x, y) => {
        const state = store.state;
        if (!state.image_path || !state.point_edit_mode) return;

        // Hide surface presets card first, as we are clicking a new point
        document.getElementById('surface-presets-card').style.display = 'none';

        console.log(`Canvas SAM click at coordinate: ${x}, ${y}`);
        await triggerSAMSelection(x, y, editor);
    };

    // Close floating quick actions menu on click
    editor.canvas.addEventListener('mousedown', () => {
        document.getElementById('quick-actions').style.display = 'none';
        document.querySelectorAll('.object-overlay').forEach(el => el.classList.remove('active'));
    });

    // Mode selector tabs
    const tabRedesign = document.getElementById('tab-flow-redesign');
    const tabObject = document.getElementById('tab-flow-object');

    tabRedesign?.addEventListener('click', () => {
        tabRedesign.classList.add('active');
        tabObject?.classList.remove('active');
        enterRedesignMode(editor);
    });

    tabObject?.addEventListener('click', () => {
        tabObject.classList.add('active');
        tabRedesign?.classList.remove('active');
        enterObjectMode(editor);
    });

    // Object Context Menu prompt handling
    const quickPromptInput = document.getElementById('quick-prompt-input');
    const quickPromptSubmit = document.getElementById('quick-prompt-submit');

    quickPromptSubmit?.addEventListener('click', (e) => {
        e.stopPropagation();
        const promptText = quickPromptInput.value.trim();
        if (!promptText) return;

        let currentIntent = store.state.intent;
        if (currentIntent === 'full_redesign') {
            currentIntent = 'replace_object';
        }

        store.setState({
            intent: currentIntent,
            prompt: promptText
        });

        document.getElementById('quick-actions').style.display = 'none';
        quickPromptInput.value = '';

        const runBtn = document.getElementById('run-task-btn');
        if (runBtn) {
            runBtn.click();
        }
    });

    quickPromptInput?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.stopPropagation();
            quickPromptSubmit?.click();
        }
    });

    // Load timeline initially
    setTimeout(() => {
        if (window.loadVersionTimeline) window.loadVersionTimeline();
    }, 100);
}

window.loadVersionTimeline = async () => {
    const state = store.state;
    const project_id = state.project_id || "c5668b6a-a2c6-439e-a4cf-dbc2e99db645";
    const response = await fetch(`/api/v1/versions/project/${project_id}`);
    if (!response.ok) return;

    const versions = await response.json();
    const container = document.getElementById('version-timeline');
    if (!container) return;

    container.innerHTML = '';
    // Sort ascending by version number
    versions.sort((a, b) => a.version_number - b.version_number);

    versions.forEach(v => {
        const thumbCard = document.createElement('div');
        thumbCard.className = 'version-thumb-container';
        thumbCard.style.display = 'flex';
        thumbCard.style.flexDirection = 'column';
        thumbCard.style.alignItems = 'center';
        thumbCard.style.cursor = 'pointer';
        thumbCard.style.margin = '0 8px';

        const imgUrl = v.thumbnail_url || "/data/placeholder.png";

        const thumb = document.createElement('img');
        thumb.src = imgUrl;
        thumb.className = 'timeline-thumb';
        if (state.image_path === imgUrl) {
            thumb.classList.add('active');
        }

        const label = document.createElement('span');
        label.innerText = v.name;
        label.style.fontSize = '0.7rem';
        label.style.color = '#fff';
        label.style.marginTop = '4px';
        label.style.textAlign = 'center';
        label.style.maxWidth = '80px';
        label.style.whiteSpace = 'nowrap';
        label.style.overflow = 'hidden';
        label.style.textOverflow = 'ellipsis';

        thumbCard.appendChild(thumb);
        thumbCard.appendChild(label);

        thumbCard.onclick = async () => {
            if (confirm(`Восстановить версию ${v.name}?`)) {
                const session_id = state.session_id || "00000000-0000-0000-0000-000000000000";

                const restoreResp = await fetch(`/api/v1/sessions/${session_id}/restore-version/${v.id}`, { method: 'POST' });
                if (restoreResp.ok) {
                    const updatedSession = await restoreResp.json();

                    store.setState({
                        image_path: imgUrl,
                        session_id: updatedSession.session_id,
                        selected_object: null,
                        session_clicks: []
                    });

                    editor.clearMask();
                    const btnUndo = document.getElementById('btn-session-undo');
                    if (btnUndo) btnUndo.style.display = 'none';
                    const quickActions = document.getElementById('quick-actions');
                    if (quickActions) quickActions.style.display = 'none';
                    const presetsCard = document.getElementById('surface-presets-card');
                    if (presetsCard) presetsCard.style.display = 'none';

                    const img = new Image();
                    img.onload = () => {
                        editor.loadImage(img);
                        if (window.editorApp && typeof window.editorApp.runSceneAnalysis === 'function') {
                            window.editorApp.runSceneAnalysis(imgUrl);
                        }
                    };
                    img.src = imgUrl;

                    document.getElementById('result-section').style.display = 'none';
                    document.getElementById('editor-section').style.display = 'block';

                    window.loadVersionTimeline();
                } else {
                    alert("Не удалось восстановить версию");
                }
            }
        };

        container.appendChild(thumbCard);
    });
};

async function uploadReferenceFile(file) {
    const refDropZone = document.getElementById('ref-drop-zone');
    const previewContainer = document.getElementById('ref-preview-container');
    const previewThumb = document.getElementById('ref-preview-thumb');
    const previewName = document.getElementById('ref-preview-name');

    const formData = new FormData();
    formData.append('file', file);

    try {
        console.log("Uploading reference image...");
        const response = await fetch('/api/v1/upload/reference', { method: 'POST', body: formData });
        if (!response.ok) throw new Error("Reference upload failed");

        const data = await response.json();
        console.log("Reference image uploaded successfully, path:", data.path);
        store.setState({ reference_image_path: data.path });

        // Show thumbnail
        const reader = new FileReader();
        reader.onload = (event) => {
            previewThumb.src = event.target.result;
        };
        reader.readAsDataURL(file);

        previewName.innerText = file.name;
        previewContainer.style.display = 'flex';
        refDropZone.style.display = 'none';
    } catch (err) {
        console.error("Reference upload error:", err);
        alert("Не удалось загрузить референс: " + err.message);
    }
}

async function uploadReferenceUrl(url) {
    const refDropZone = document.getElementById('ref-drop-zone');
    const previewContainer = document.getElementById('ref-preview-container');
    const previewThumb = document.getElementById('ref-preview-thumb');
    const previewName = document.getElementById('ref-preview-name');

    try {
        console.log("Downloading reference image from URL:", url);
        const response = await fetch('/api/v1/upload/url', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url: url })
        });
        if (!response.ok) throw new Error("Reference URL download failed");

        const data = await response.json();
        console.log("Reference URL downloaded successfully, path:", data.path);
        store.setState({ reference_image_path: data.path });

        // Show thumbnail
        previewThumb.src = data.path; // data.path is the public URL
        previewName.innerText = "Изображение по ссылке";
        previewContainer.style.display = 'flex';
        if (refDropZone) refDropZone.style.display = 'none';
    } catch (err) {
        console.error("Reference URL upload error:", err);
        alert("Не удалось загрузить изображение по ссылке: " + err.message);
    }
}

async function triggerSurfaceSelection(surfaceType, editor) {
    const state = store.state;
    const indicator = document.getElementById('status-indicator');
    if (indicator) {
        indicator.style.display = 'flex';
        document.getElementById('stage-text').innerText = `ИИ выделяет ${surfaceType === 'wall' ? 'стены' : surfaceType === 'floor' ? 'пол' : 'потолок'}...`;
    }

    try {
        const response = await fetch('/api/v1/vision/segment_surface', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                image_id: state.image_path,
                project_id: state.project_id,
                surface_type: surfaceType
            })
        });
        if (!response.ok) throw new Error("Surface segmentation failed");
        const data = await response.json();

        if (data.mask_path || data.mask_base64) {
            const maskSrc = data.mask_path || ('data:image/png;base64,' + data.mask_base64);
            await editor.setMask(maskSrc);

            const surfaceObj = { label: surfaceType, confidence: 1.0, bbox: [0, 0, 0, 0] };
            store.setState({ selected_object: surfaceObj });
            showSurfacePresets(surfaceType, editor);
        }
    } catch (err) {
        console.error("Surface Selection failed", err);
        alert("Не удалось сегментировать поверхность: " + err.message);
    } finally {
        if (indicator) indicator.style.display = 'none';
    }
}

async function triggerSAMSelection(x, y, editor) {
    const state = store.state;
    const indicator = document.getElementById('status-indicator');
    if (indicator) {
        indicator.style.display = 'flex';
        document.getElementById('stage-text').innerText = 'ИИ выделяет объект...';
    }

    // Accumulate click coordinates
    const clicks = [...(state.session_clicks || [])];
    clicks.push({ x: Math.round(x), y: Math.round(y), label: 1 });
    store.setState({ session_clicks: clicks });

    try {
        let response;
        let data;

        if (state.session_id) {
            console.log(`Sending clicks to session ${state.session_id}:`, clicks);
            response = await fetch(`/api/v1/sessions/${state.session_id}/click`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    image_path: state.image_path,
                    clicks: clicks
                })
            });
            data = await response.json();
        } else {
            console.warn("Session not active, using stateless fallback");
            response = await fetch('/api/v1/vision/select_object', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    image_id: state.image_path,
                    x: Math.round(x),
                    y: Math.round(y)
                })
            });
            data = await response.json();
        }

        if (data.mask_path) {
            await editor.setMask(data.mask_path);
            if (data.svg_path) {
                editor.setSvgPath(data.svg_path);
            }

            // Show session Undo button
            const btnUndo = document.getElementById('btn-session-undo');
            if (btnUndo) btnUndo.style.display = 'block';

            if (data.object) {
                store.setState({ selected_object: data.object });
                const label = data.object.label;
                if (label === 'wall' || label === 'floor' || label === 'ceiling') {
                    console.log(`SAM clicked background area. Mapped by backend to surface: ${label}`);
                    showSurfacePresets(label, editor);
                    showQuickActions(x, y, data.object, editor.canvas);
                } else {
                    showQuickActions(x, y, data.object, editor.canvas);
                }
            } else {
                // Safe spatial fallback if backend mapping failed
                let guessedLabel = "wall";
                const relativeY = y / editor.canvas.height;
                if (relativeY < 0.25) guessedLabel = "ceiling";
                else if (relativeY > 0.75) guessedLabel = "floor";

                console.log(`SAM clicked background area. Spatial fallback: ${guessedLabel}`);
                const guessedObj = { label: guessedLabel, confidence: 1.0, bbox: [0, 0, 0, 0] };
                store.setState({ selected_object: guessedObj });
                showSurfacePresets(guessedLabel, editor);
                showQuickActions(x, y, guessedObj, editor.canvas);
            }
        }
    } catch (err) {
        console.error("SAM Selection failed", err);
    } finally {
        if (indicator) indicator.style.display = 'none';
    }
}

function showSurfacePresets(surfaceType, editor) {
    const presetsCard = document.getElementById('surface-presets-card');
    const presetsTitle = document.getElementById('surface-title');
    const presetsGrid = document.getElementById('surface-presets-grid');

    if (!presetsCard || !presetsTitle || !presetsGrid) return;

    const labelMap = { wall: "Стены", floor: "Пол", ceiling: "Потолок" };
    presetsTitle.innerText = `Материал для: ${labelMap[surfaceType] || surfaceType}`;

    presetsGrid.innerHTML = '';
    const presets = SURFACE_PRESETS[surfaceType] || [];

    presets.forEach(p => {
        const item = document.createElement('div');
        item.className = 'gallery-item';
        item.innerHTML = `
            <img src="${p.img}" alt="${p.label}">
            <div style="font-size: 0.65rem; text-align: center; margin-top: 3px; font-weight: 600; color: var(--text-main);">${p.label}</div>
        `;

        item.onclick = () => {
            presetsGrid.querySelectorAll('.gallery-item').forEach(i => i.classList.remove('active'));
            item.classList.add('active');

            console.log(`Selected preset material ${p.name} for ${surfaceType}`);
            store.setState({
                intent: 'recolor_object',
                prompt: p.prompt
            });

            // Automatically select run button text to adapt
            const btn = document.getElementById('run-task-btn');
            if (btn) btn.innerText = `Преобразить ${labelMap[surfaceType].toLowerCase()} ✨`;
        };

        presetsGrid.appendChild(item);
    });

    presetsCard.style.display = 'block';
    presetsCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function showQuickActions(x, y, obj, canvas) {
    const el = document.getElementById('quick-actions');
    const rect = canvas.getBoundingClientRect();
    const scale = rect.width / canvas.width;

    el.style.display = 'block';
    el.style.left = `${rect.left + x * scale}px`;
    el.style.top = `${rect.top + y * scale - 95}px`;
}

function enterRedesignMode(editor) {
    store.setState({
        intent: 'full_redesign',
        point_edit_mode: false,
        selected_object: null
    });

    const tabRedesign = document.getElementById('tab-flow-redesign');
    const tabObject = document.getElementById('tab-flow-object');
    tabRedesign?.classList.add('active');
    tabObject?.classList.remove('active');

    document.getElementById('flow-select-section').style.display = 'none';
    document.getElementById('editor-section').style.display = 'block';

    // Show Flow 1 controls, hide Flow 2 controls
    document.getElementById('flow-redesign-controls').style.display = 'block';
    document.getElementById('flow-object-controls').style.display = 'none';
    document.getElementById('surface-pills').style.display = 'none';
    document.getElementById('overlays-container').style.display = 'none';

    // Collapse style and reference accordions by default
    const stylesContainer = document.getElementById('styles-container');
    const toggleStylesBtn = document.getElementById('toggle-styles-btn');
    if (stylesContainer) stylesContainer.style.display = 'none';
    if (toggleStylesBtn) toggleStylesBtn.classList.remove('active');

    const referenceContainer = document.getElementById('reference-container');
    const toggleRefBtn = document.getElementById('toggle-ref-btn');
    if (referenceContainer) referenceContainer.style.display = 'none';
    if (toggleRefBtn) toggleRefBtn.classList.remove('active');

    // Clear masks
    editor.clearMask();
    editor.setTool('brush');

    const btnUndo = document.getElementById('btn-session-undo');
    if (btnUndo) btnUndo.style.display = 'none';
    store.setState({ session_clicks: [] });

    const badge = document.getElementById('mode-badge');
    if (badge) badge.innerText = "Полный редизайн";

    const runBtn = document.getElementById('run-task-btn');
    if (runBtn) runBtn.innerText = "Создать новый дизайн ✨";

    console.log("Entered Redesign Mode");
}

function enterObjectMode(editor) {
    store.setState({
        intent: 'edit',
        point_edit_mode: true,
        selected_object: null
    });

    const tabRedesign = document.getElementById('tab-flow-redesign');
    const tabObject = document.getElementById('tab-flow-object');
    tabObject?.classList.add('active');
    tabRedesign?.classList.remove('active');

    document.getElementById('flow-select-section').style.display = 'none';
    document.getElementById('editor-section').style.display = 'block';

    // Show Flow 2 controls, hide Flow 1 controls
    document.getElementById('flow-redesign-controls').style.display = 'none';
    document.getElementById('flow-object-controls').style.display = 'block';
    document.getElementById('surface-pills').style.display = 'flex';
    document.getElementById('overlays-container').style.display = 'block';

    editor.setTool('automask');

    const btnUndo = document.getElementById('btn-session-undo');
    if (btnUndo) btnUndo.style.display = 'none';
    store.setState({ session_clicks: [] });

    const badge = document.getElementById('mode-badge');
    if (badge) badge.innerText = "Точечная проработка";

    const runBtn = document.getElementById('run-task-btn');
    if (runBtn) runBtn.innerText = "Применить изменения 🎯";

    console.log("Entered Object Mode");
}

function exitToFlowSelection() {
    document.getElementById('editor-section').style.display = 'none';
    document.getElementById('result-section').style.display = 'none';
    document.getElementById('flow-select-section').style.display = 'block';

    // Clear selections
    document.querySelectorAll('.surface-pill').forEach(p => p.classList.remove('active'));
    document.getElementById('surface-presets-card').style.display = 'none';

    const btnUndo = document.getElementById('btn-session-undo');
    if (btnUndo) btnUndo.style.display = 'none';
    store.setState({ session_clicks: [] });

    console.log("Exited back to Flow Selection");
}
