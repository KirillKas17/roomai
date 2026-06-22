import { CanvasEditor } from './canvas_editor.js';
import { LayerManager } from './layer_manager.js';
import { CompareSlider } from './compare_slider.js';
import { setupDebugPanel } from '../core/debug.js';
import { store } from '../core/state.js';
import { ToolManager } from '../core/tools.js';
import { initUIBindings } from '../core/ui_bridge.js';
import { runGeneration } from '../core/generate.js';

class EditorApp {
    constructor() {
        this.canvas = document.getElementById('editor-canvas');
        if (!this.canvas) return;

        this.canvasEditor = new CanvasEditor(this.canvas);
        this.layerManager = new LayerManager();
        this.toolManager = new ToolManager(this.canvasEditor);
        this.compareSlider = null;
        this.init();
    }

    init() {
        // Setup Brush Size Slider and Cursor events
        const brushSlider = document.getElementById('brush-size-slider');
        const brushVal = document.getElementById('brush-size-val');
        const brushCursor = document.getElementById('brush-cursor');
        const canvasContainer = document.getElementById('canvas-wrapper');

        if (brushSlider) {
            brushSlider.addEventListener('input', (e) => {
                const val = e.target.value;
                if (brushVal) brushVal.innerText = `${val}px`;
                this.canvasEditor.setBrushSize(parseInt(val));

                // Update cursor size instantly
                if (brushCursor) {
                    brushCursor.style.width = `${val}px`;
                    brushCursor.style.height = `${val}px`;
                }
            });
        }

        if (canvasContainer && brushCursor) {
            canvasContainer.addEventListener('mouseenter', () => {
                if (store.state.tool === 'brush' || store.state.tool === 'erase') {
                    brushCursor.style.display = 'block';
                    const val = brushSlider ? brushSlider.value : 20;
                    brushCursor.style.width = `${val}px`;
                    brushCursor.style.height = `${val}px`;
                } else {
                    brushCursor.style.display = 'none';
                }
            });

            canvasContainer.addEventListener('mousemove', (e) => {
                if (store.state.tool === 'brush' || store.state.tool === 'erase') {
                    const rect = canvasContainer.getBoundingClientRect();
                    const x = e.clientX - rect.left;
                    const y = e.clientY - rect.top;
                    brushCursor.style.left = `${x}px`;
                    brushCursor.style.top = `${y}px`;
                    brushCursor.style.display = 'block';
                } else {
                    brushCursor.style.display = 'none';
                }
            });

            canvasContainer.addEventListener('mouseleave', () => {
                brushCursor.style.display = 'none';
            });
        }

        initUIBindings(this.canvasEditor);

        const runButtons = ['run-task-btn', 'run-redesign-btn', 'run-object-btn'];
        runButtons.forEach(id => {
            document.getElementById(id)?.addEventListener('click', (e) => {
                e?.preventDefault();
                runGeneration(this.canvasEditor, (taskId) => this.pollTask(taskId));
            });
        });

        const fileInput = document.getElementById('file-input');
        fileInput?.addEventListener('change', (e) => this.handleImageUpload(e));

        // Drag and Drop support
        const dropZone = document.getElementById('drop-zone');
        if (dropZone) {
            ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
                dropZone.addEventListener(eventName, (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                }, false);
            });

            dropZone.addEventListener('drop', (e) => {
                const dt = e.dataTransfer;
                const files = dt.files;
                if (files.length > 0) {
                    fileInput.files = files;
                    this.handleImageUpload({ target: { files: files } });
                }
            }, false);
        }

        store.subscribe((state) => {
            this.updateUIState(state);
        });

        window.addEventListener('resize', () => {
            if (store.state.semantic_objects.length > 0) {
                this.renderOverlays(store.state.semantic_objects);
            }
        });

        // Budget selector buttons for Shopping List
        const btnBalanced = document.getElementById('btn-budget-balanced');
        const btnEconomy = document.getElementById('btn-budget-economy');
        const btnPremium = document.getElementById('btn-budget-premium');

        const selectBudget = (budget) => {
            [btnBalanced, btnEconomy, btnPremium].forEach(btn => {
                if (btn) btn.classList.toggle('active', btn.dataset.budget === budget);
            });
            this.loadShoppingList(budget);
        };

        btnBalanced?.addEventListener('click', () => selectBudget('balanced'));
        btnEconomy?.addEventListener('click', () => selectBudget('economy'));
        btnPremium?.addEventListener('click', () => selectBudget('premium'));

        const btnCancelGen = document.getElementById('btn-cancel-generation');
        btnCancelGen?.addEventListener('click', async () => {
            const taskId = store.state.current_task_id;
            const uid = store.state.user_id;
            if (!taskId) {
                alert('Нет active task ID.');
                return;
            }
            try {
                const resp = await fetch(`/api/v1/tasks/${taskId}/cancel`, {
                    method: 'POST',
                    headers: { 'Authorization': `Bearer ${store.state.access_token || uid}` }
                });
                if (resp.ok) {
                    console.log('Отмена отправлена.');
                } else {
                    const err = await resp.json();
                    alert('Не удалось отменить задачу: ' + (err.detail || 'Неизвестная ошибка'));
                }
            } catch (err) {
                console.error('Ошибка отмены задачи:', err);
            }
        });

        // Initialize default tool state
        this.toolManager.setActiveTool('automask');

        // Sync Auth Token and load user billing status
        store.syncAuth().then(() => {
            this.refreshBillingStatus();
        });
    }

    async refreshBillingStatus() {
        const uid = store.state.user_id;
        try {
            const res = await fetch(`/api/v1/mobile/billing/status?user_id=${uid}`);
            if (res.ok) {
                const data = await res.json();
                store.setState({
                    is_pro: data.is_pro,
                    free_generations_left: data.free_generations_left
                });

                // Update UI Elements
                const proBadge = document.querySelector('.secondary-btn.btn-sm.btn-icon-wrapper[style*="border-color: #eab308"]');
                if (proBadge) {
                    if (data.is_pro) {
                        proBadge.innerHTML = '✨ PRO ACTIVE';
                        proBadge.style.background = '#eab308';
                        proBadge.style.color = '#000';
                        document.body.classList.add('premium-active');
                    } else {
                        proBadge.innerHTML = `⭐ PRO (${data.free_generations_left} left)`;
                    }
                }
            }
        } catch (err) {
            console.error("Failed to fetch billing status", err);
        }
    }

    updateUIState(state) {
        const btnRedesign = document.getElementById('run-redesign-btn');
        const btnObject = document.getElementById('run-object-btn');
        const btnLegacy = document.getElementById('run-task-btn');

        [btnRedesign, btnObject, btnLegacy].forEach(btn => {
            if (!btn) return;
            btn.disabled = state.loading;
            if (state.loading) {
                btn.innerText = 'ИИ преображает комнату...';
            } else {
                if (btn.id === 'run-redesign-btn' || store.state.intent === 'full_redesign') {
                    btn.innerText = 'Создать новый дизайн ✨';
                } else {
                    btn.innerText = 'Применить изменения 🎯';
                }
            }
        });

        const indicator = document.getElementById('status-indicator');
        if (indicator) {
            indicator.style.display = state.loading ? 'flex' : 'none';
        }

        if (state.loading) {
            // Reset timeline steps on generation start
            document.querySelectorAll('.timeline-step').forEach(el => {
                el.classList.remove('active', 'completed');
            });
            const firstStep = document.getElementById('step-preprocess');
            if (firstStep) firstStep.classList.add('active');

            const progressBar = document.getElementById('generation-progress-bar');
            const progressPercent = document.getElementById('progress-percent');
            if (progressBar) progressBar.style.width = '0%';
            if (progressPercent) progressPercent.innerText = '0%';

            const warningEl = document.getElementById('degraded-warning');
            if (warningEl) warningEl.style.display = 'none';
        }

        if (state.selected_object) {
            // Highlight active overlay
            document.querySelectorAll('.object-overlay').forEach(el => {
                const isActive = el.title === state.selected_object.label;
                el.classList.toggle('active', isActive);
            });
        }
    }

    async handleImageUpload(e) {
        const file = e.target.files[0];
        if (!file) return;

        console.log("Starting upload for file:", file.name);

        const indicator = document.getElementById('status-indicator');
        if (indicator) {
            indicator.style.display = 'flex';
            document.getElementById('stage-text').innerText = 'Загружаем фото...';
        }

        const reader = new FileReader();
        reader.onload = (event) => {
            const img = new Image();
            img.onload = () => {
                console.log("Image loaded into memory, updating canvas");
                this.canvasEditor.loadImage(img);
            };
            img.src = event.target.result;

            // Save original image base64 for before/after compare slider
            this.uploadedImageBase64 = event.target.result;

            // Set image preview in flow selection screen
            const flowPreview = document.getElementById('flow-select-preview-img');
            if (flowPreview) flowPreview.src = event.target.result;
        };
        reader.readAsDataURL(file);

        const formData = new FormData();
        formData.append('file', file);
        try {
            console.log("Uploading to server...");
            const response = await fetch('/api/v1/upload/', {
                method: 'POST',
                body: formData,
                headers: { 'Authorization': `Bearer ${store.state.access_token || store.state.user_id}` }
            });
            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.detail || "Upload failed");
            }
            const data = await response.json();
            console.log("Upload successful, path:", data.path);
            store.setState({ image_path: data.path });

            if (indicator) {
                document.getElementById('stage-text').innerText = 'ИИ анализирует пространство...';
            }

            // Create editing session
            try {
                const sessionResp = await fetch('/api/v1/sessions/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'Authorization': `Bearer ${store.state.access_token || store.state.user_id}`
                    },
                    body: JSON.stringify({ project_id: store.state.project_id })
                });
                if (sessionResp.ok) {
                    const sessionData = await sessionResp.json();
                    store.setState({ session_id: sessionData.session_id, session_clicks: [] });
                    console.log("Session created on upload:", sessionData.session_id);
                } else {
                    console.error("Failed to create session on upload");
                }
            } catch (sessErr) {
                console.error("Session creation error:", sessErr);
            }

            // Trigger auto-detection and suggestions
            await this.runSceneAnalysis(data.path);

            // Show Flow Selection Page after upload
            document.getElementById('upload-section').style.display = 'none';
            document.getElementById('flow-select-section').style.display = 'block';

            if (indicator) indicator.style.display = 'none';
        } catch (err) {
            console.error('Upload failed:', err);
            // Professional error UI instead of alert
            if (indicator) indicator.style.display = 'none';
            this.showErrorMessage("Ошибка загрузки: " + err.message);

            // Rollback UI
            document.getElementById('upload-section').style.display = 'block';
            document.getElementById('flow-select-section').style.display = 'none';
            document.getElementById('editor-section').style.display = 'none';
        }
    }

    showErrorMessage(msg) {
        const dropZone = document.getElementById('drop-zone');
        if (dropZone) {
            const originalContent = dropZone.innerHTML;
            dropZone.style.borderColor = '#ef4444';
            dropZone.innerHTML = `
                <div style="color: #ef4444; font-weight: bold; margin-bottom: 1rem;">${msg}</div>
                <button type="button" class="secondary-btn" id="btn-retry-upload">Попробовать снова</button>
            `;
            document.getElementById('btn-retry-upload')?.addEventListener('click', (e) => {
                e.stopPropagation();
                dropZone.style.borderColor = '';
                dropZone.innerHTML = originalContent;
            });
        } else {
            alert(msg);
        }
    }

    async runSceneAnalysis(imagePath) {
        try {
            const response = await fetch('/api/v1/vision/semantic_map', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${store.state.access_token || store.state.user_id}`
                },
                body: JSON.stringify({ image_id: imagePath })
            });
            const data = await response.json();

            store.setState({ semantic_objects: data.objects });
            this.renderOverlays(data.objects);
            this.renderSuggestions(data);

            const roomTypeTag = document.getElementById('room-type-tag');
            if (roomTypeTag && data.room_type) {
                roomTypeTag.innerText = `Обнаружена: ${data.room_type}`;
            }
        } catch (err) {
            console.error("Analysis failed", err);
        }
    }

    renderOverlays(objects) {
        const container = document.getElementById('overlays-container');
        if (!container) return;
        container.innerHTML = '';

        const canvas = this.canvas;
        const rect = canvas.getBoundingClientRect();
        const scale = rect.width / canvas.width;

        objects.forEach(obj => {
            const [x1, y1, x2, y2] = obj.bbox;
            const overlay = document.createElement('div');
            overlay.className = 'object-overlay';
            overlay.style.left = `${x1 * scale}px`;
            overlay.style.top = `${y1 * scale}px`;
            overlay.style.width = `${(x2 - x1) * scale}px`;
            overlay.style.height = `${(y2 - y1) * scale}px`;
            overlay.title = obj.label;

            overlay.onclick = (e) => {
                e.stopPropagation();
                const centerX = (x1 + x2) / 2;
                const centerY = (y1 + y2) / 2;
                this.canvasEditor.onSAMClick(centerX, centerY);

                // Active UI state
                document.querySelectorAll('.object-overlay').forEach(el => el.classList.remove('active'));
                overlay.classList.add('active');
            };

            container.appendChild(overlay);
        });
    }

    renderSuggestions(data) {
        const chips = [
            "💡 Сделать светлее",
            "🪴 Добавить растения",
            "🛋 Обновить мебель",
            "✨ Премиальный стиль",
            "🏨 Как дизайнерский отель",
            "☀ Больше естественного света"
        ];

        if (data.objects) {
            const sofa = data.objects.find(o => o.label === 'sofa');
            if (sofa) chips.push("🛋 Обновить диван");

            const windowObj = data.objects.find(o => o.label === 'window');
            if (windowObj) chips.push("🖼 Повесить шторы");
        }

        if (typeof globalThis.updateSmartChips === 'function') {
            globalThis.updateSmartChips(chips);
        }
    }

    pollTask(taskId) {
        const uid = store.state.user_id;
        const token = store.state.access_token || uid;

        let retryCount = 0;
        const maxRetries = 3;

        const startStream = () => {
            const eventSource = new EventSource(`/api/v1/tasks/${taskId}/stream?token=${token}`);

            eventSource.addEventListener('update', (e) => {
                const task = JSON.parse(e.data);
                // ... logic ...
                this._handleTaskUpdate(task, eventSource);
            });

            eventSource.addEventListener('error', (e) => {
                console.error("SSE Connection Error:", e);
                eventSource.close();

                if (retryCount < maxRetries) {
                    retryCount++;
                    const delay = Math.pow(2, retryCount) * 1000;
                    console.log(`Retrying SSE in ${delay}ms...`);
                    setTimeout(startStream, delay);
                } else {
                    store.setState({ loading: false });
                    alert('Сбой соединения с сервером. Пожалуйста, проверьте подключение к сети.');
                }
            });
        };

        startStream();
    }

    _handleTaskUpdate(task, eventSource) {
        const stage = task.current_stage;
        const status = task.status;

        const warningEl = document.getElementById('degraded-warning');
        const confidenceEl = document.getElementById('degraded-confidence');
        if (task.degraded_mode) {
            if (warningEl) warningEl.style.display = 'block';
            if (confidenceEl) confidenceEl.innerText = task.confidence_score !== undefined ? task.confidence_score.toFixed(2) : '0.35';
        } else {
            if (warningEl) warningEl.style.display = 'none';
        }

        if (task.preview_url) {
            this.showPreview(task.preview_url);
        }

        if (status === 'completed') {
            eventSource.close();
            store.setState({ loading: false });
            this.refreshBillingStatus(); // Update limits after generation

            const newImageUrl = task.result.image_url;
            store.setState({
                image_path: newImageUrl,
                selected_object: null,
                session_clicks: []
            });

            this.canvasEditor.clearMask();
            const btnUndo = document.getElementById('btn-session-undo');
            if (btnUndo) btnUndo.style.display = 'none';
            const quickActions = document.getElementById('quick-actions');
            if (quickActions) quickActions.style.display = 'none';
            const presetsCard = document.getElementById('surface-presets-card');
            if (presetsCard) presetsCard.style.display = 'none';

            const img = new Image();
            img.onload = () => {
                this.canvasEditor.loadImage(img);
                this.runSceneAnalysis(newImageUrl);
            };
            img.src = newImageUrl;

            this.showResult(task.result);
            if (window.loadVersionTimeline) {
                window.loadVersionTimeline();
            }
        } else if (status === 'failed') {
            eventSource.close();
            store.setState({ loading: false });
            alert('Ошибка: ' + task.error);
        } else if (status === 'cancelled' || status === 'superseded') {
            eventSource.close();
            store.setState({ loading: false });
            alert('Генерация отменена: статус ' + status);
        }
        this.updateProgress(task);
    }

    showPreview(previewUrl) {
        console.log("Showing intermediate preview, URL:", previewUrl);
        const resultSection = document.getElementById('result-section');
        if (!resultSection) return;
        resultSection.style.display = 'block';

        // Draggable Before/After Compare Slider Integration
        const sliderContainer = document.getElementById('result-slider-container');
        if (sliderContainer) {
            const beforeUrl = this.uploadedImageBase64 || store.state.image_path;
            const afterUrl = previewUrl;
            if (!this.compareSlider) {
                this.compareSlider = new CompareSlider(sliderContainer, beforeUrl, afterUrl);
            } else {
                this.compareSlider.updateImages(beforeUrl, afterUrl);
            }
        }
    }

    updateProgress(task) {
        const stageText = document.getElementById('stage-text');
        const stageLabels = {
            'preprocess': '🧠 ИИ изучает геометрию комнаты...',
            'prompt_parse': '🛋 Распознаём стиль, материалы и сценарий...',
            'prepare_depth': '📐 Замеряем стены, пол и перспективу...',
            'mask_prepare': '✂ Готовим точные области для редизайна...',
            'generation': '🎨 Создаём новый интерьер...',
            'postprocess': '✨ Улучшаем свет, тени и финальный рендер...',
            'save_results': '💾 Сохраняем результат...',
            'create_version': '🗂 Создаём версию проекта...',
            'complete': '✅ Готово! Подбираем рекомендации...'
        };
        const stageProgress = {
            'preprocess': 12,
            'prompt_parse': 32,
            'prepare_depth': 42,
            'mask_prepare': 55,
            'generation': 72,
            'postprocess': 88,
            'save_results': 94,
            'create_version': 97,
            'complete': 100
        };
        const percent = task.status === 'completed' ? 100 : (stageProgress[task.current_stage] || 0);
        if (stageText) stageText.innerText = stageLabels[task.current_stage] || 'Работаем над интерьером...';

        const progressBar = document.getElementById('generation-progress-bar');
        const progressPercent = document.getElementById('progress-percent');
        if (progressBar) progressBar.style.width = `${percent}%`;
        if (progressPercent) progressPercent.innerText = `${percent}%`;

        // Update step states in activity-timeline
        const steps = ['preprocess', 'prompt_parse', 'generation', 'postprocess'];
        let currentStep = 'preprocess';

        if (task.current_stage === 'preprocess' || task.current_stage === 'prepare_depth') {
            currentStep = 'preprocess';
        } else if (task.current_stage === 'prompt_parse' || task.current_stage === 'mask_prepare') {
            currentStep = 'prompt_parse';
        } else if (task.current_stage === 'generation') {
            currentStep = 'generation';
        } else if (task.current_stage === 'postprocess' || task.current_stage === 'save_results' || task.current_stage === 'create_version' || task.current_stage === 'complete') {
            currentStep = 'postprocess';
        }

        const currentIndex = steps.indexOf(currentStep);

        steps.forEach((step, idx) => {
            const el = document.getElementById(`step-${step}`);
            if (!el) return;

            el.classList.remove('active', 'completed');
            if (idx < currentIndex) {
                el.classList.add('completed');
            } else if (idx === currentIndex) {
                el.classList.add('active');
            }
        });
    }

    showResult(result) {
        console.log("Showing result, data:", result);
        const resultSection = document.getElementById('result-section');
        if (!resultSection) return;
        resultSection.style.display = 'block';

        // Draggable Before/After Compare Slider Integration
        const sliderContainer = document.getElementById('result-slider-container');
        if (sliderContainer) {
            const beforeUrl = this.uploadedImageBase64 || store.state.image_path;
            const afterUrl = result.image_url;
            if (!this.compareSlider) {
                this.compareSlider = new CompareSlider(sliderContainer, beforeUrl, afterUrl);
            } else {
                this.compareSlider.updateImages(beforeUrl, afterUrl);
            }
        }

        // Designer Tips
        const list = document.getElementById('recommendations-list');
        if (list) {
            list.innerHTML = '';
            const tips = result.metadata?.scene_analysis?.recommendations || ["ИИ рекомендует добавить теплого света для уюта."];
            tips.forEach(t => {
                const li = document.createElement('li');
                li.innerText = t;
                list.appendChild(li);
            });
        }

        // Load Shopping List products
        this.loadShoppingList("balanced");

        // Developer Debug Panel Integration
        const debugInfo = document.getElementById('debug-info');
        const gen = result.metadata?.generation;
        if (debugInfo && gen) {
            debugInfo.innerHTML = `
                <div style="border-top: 1px solid #ccc; margin-top: 10px; padding-top: 10px; font-family: monospace; font-size: 0.75rem; line-height: 1.4;">
                    <strong style="color: #333;">[ Developer Debug Panel ]</strong><br>
                    • Selected Model: <span style="color:#0088cc; font-weight: bold;">${gen.model || 'Unknown'}</span><br>
                    • Provider: <span style="color:#0088cc; font-weight: bold;">${gen.provider || 'Unknown'}</span><br>
                    • Scheduler: <span style="color:#0088cc; font-weight: bold;">${gen.scheduler || 'Unknown'}</span><br>
                    • CFG Scale: <span style="color:#0088cc; font-weight: bold;">${gen.cfg || 'Unknown'}</span><br>
                    • Steps: <span style="color:#0088cc; font-weight: bold;">${gen.steps || 'Unknown'}</span><br>
                    • Seed: <span style="color:#0088cc; font-weight: bold;">${gen.seed || 'Unknown'}</span><br>
                    • Positive Prompt: <div style="background:#f4f4f4; padding:5px; border: 1px solid #ddd; margin:5px 0; color:#333; max-height:80px; overflow-y:auto; word-break:break-all;">${gen.final_positive_prompt || 'None'}</div>
                    • Negative Prompt: <div style="background:#f4f4f4; padding:5px; border: 1px solid #ddd; margin:5px 0; color:#c00; max-height:80px; overflow-y:auto; word-break:break-all;">${gen.final_negative_prompt || 'None'}</div>
                    • Active Style: <span style="color:#0088cc; font-weight: bold;">${gen.active_style_layers || 'None'}</span><br>
                    • VRAM Usage: <span style="color:#0088cc; font-weight: bold;">${gen.vram_usage || 'Unknown'}</span>
                </div>
            `;
            // Automatically expand the advanced tools if in debug mode
            if (store.state.debug_mode) {
                const tools = document.getElementById('advanced-tools');
                if (tools) tools.style.display = 'block';
            }
        }

        resultSection.scrollIntoView({ behavior: 'smooth' });
    }

    async loadShoppingList(budgetPreset = "balanced") {
        const state = store.state;
        const objects = state.semantic_objects || [];
        if (objects.length === 0) {
            this.renderMockShoppingList(budgetPreset);
            return;
        }

        console.log(`Loading shopping list for budget: ${budgetPreset}, objects count: ${objects.length}`);

        // Map frontend objects to SceneGraphObjectDTO
        const mappedObjects = objects.map((obj, idx) => ({
            object_id: `obj_${idx + 1}`,
            type: obj.label,
            bbox: obj.bbox,
            color: null,
            material: null,
            style_hint: state.style || null
        }));

        const payload = {
            scene_graph: {
                objects: mappedObjects
            },
            budget_preset: budgetPreset,
            ranking_mode: "ux",
            session_id: state.session_id || null,
            lambda_diversity: 0.1
        };

        try {
            const response = await fetch('/api/v1/products/compose', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${state.access_token || state.user_id}`
                },
                body: JSON.stringify(payload)
            });
            if (!response.ok) throw new Error("Failed to load shopping list");
            const data = await response.json();
            this.renderShoppingList(data);
        } catch (err) {
            console.error("Failed to compose room shopping list:", err);
            this.renderMockShoppingList(budgetPreset);
        }
    }

    renderShoppingList(data) {
        const card = document.getElementById('shopping-list-card');
        const grid = document.getElementById('products-grid');
        const totalVal = document.getElementById('total-price-val');

        if (!card || !grid) return;

        grid.innerHTML = '';

        if (!data.items || data.items.length === 0) {
            this.renderMockShoppingList('balanced');
            return;
        }

        card.style.display = 'block';
        if (totalVal) {
            totalVal.innerText = data.room_total_price.toLocaleString('ru-RU');
        }

        data.items.forEach((item, index) => {
            this.appendProductCard(grid, item, index);
            this.recordProductImpression(item.product_id, index + 1);
        });
    }

    renderMockShoppingList(budgetPreset = "balanced") {
        const card = document.getElementById('shopping-list-card');
        const grid = document.getElementById('products-grid');
        const totalVal = document.getElementById('total-price-val');

        if (!card || !grid) return;

        const catalog = {
            economy: [
                { product_id: "mock_bed_economy_1", title: "Кровать мягкая Base, 160×200", price: 18990, source: "ozon", image: "https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_bed_economy_2", title: "Кровать каркасная Loft, 160×200", price: 21490, source: "wildberries", image: "https://images.unsplash.com/photo-1566665797739-1674de7a421a?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_nightstand_economy_1", title: "Тумба прикроватная Mini", price: 3490, source: "yandex", image: "https://images.unsplash.com/photo-1616486338812-3dadae4b4ace?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_nightstand_economy_2", title: "Тумба с плетёной корзиной", price: 4290, source: "ozon", image: "https://images.unsplash.com/photo-1532323544230-7191fd51bc1b?w=300&h=220&fit=crop", affiliate_url: "#" }
            ],
            balanced: [
                { product_id: "mock_bed_balanced_1", title: "Кровать Nordic с мягким изголовьем", price: 29990, source: "ozon", image: "https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_bed_balanced_2", title: "Кровать Scandi Oak, 160×200", price: 34990, source: "yandex", image: "https://images.unsplash.com/photo-1566665797739-1674de7a421a?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_nightstand_balanced_1", title: "Тумба прикроватная Japandi", price: 6490, source: "wildberries", image: "https://images.unsplash.com/photo-1616486338812-3dadae4b4ace?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_nightstand_balanced_2", title: "Тумба с ящиком и деревом", price: 7990, source: "ozon", image: "https://images.unsplash.com/photo-1532323544230-7191fd51bc1b?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_lamp_balanced_1", title: "Торшер тёплый свет", price: 8990, source: "yandex", image: "https://images.unsplash.com/photo-1507473885765-e6ed057f782c?w=300&h=220&fit=crop", affiliate_url: "#" }
            ],
            premium: [
                { product_id: "mock_bed_premium_1", title: "Кровать Premium Fabric, 180×200", price: 54990, source: "yandex", image: "https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_bed_premium_2", title: "Кровать дизайнерская Cloud", price: 69990, source: "ozon", image: "https://images.unsplash.com/photo-1566665797739-1674de7a421a?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_nightstand_premium_1", title: "Тумба marble edition", price: 14990, source: "wildberries", image: "https://images.unsplash.com/photo-1616486338812-3dadae4b4ace?w=300&h=220&fit=crop", affiliate_url: "#" },
                { product_id: "mock_nightstand_premium_2", title: "Тумба walnut premium", price: 18990, source: "yandex", image: "https://images.unsplash.com/photo-1532323544230-7191fd51bc1b?w=300&h=220&fit=crop", affiliate_url: "#" }
            ]
        };

        const items = catalog[budgetPreset] || catalog.balanced;
        const total = items.reduce((sum, item) => sum + item.price, 0);

        card.style.display = 'block';
        grid.innerHTML = '';
        if (totalVal) totalVal.innerText = total.toLocaleString('ru-RU');

        items.forEach((item, index) => this.appendProductCard(grid, item, index));
    }

    appendProductCard(grid, item, index) {
        const cardEl = document.createElement('div');
        cardEl.className = 'product-card';

        const defaultImg = "https://images.unsplash.com/photo-1555041469-a586c61ea9bc?w=150&h=150&fit=crop";
        const itemImg = item.image || defaultImg;
        const source = item.source || "market";

        cardEl.innerHTML = `
            <img src="${itemImg}" class="product-img" alt="${item.title}">
            <div class="product-title">${item.title}</div>
            <div class="product-meta">
                <span class="product-price">${item.price.toLocaleString('ru-RU')} ₽</span>
                <span class="product-badge badge-${source}">${source}</span>
            </div>
            <span class="product-buy-btn">Купить</span>
        `;

        const buyBtn = cardEl.querySelector('.product-buy-btn');
        const handleAffiliateClick = async () => {
            const traceId = crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + Math.random().toString(36).slice(2);
            await this.recordProductClick(item.product_id, index + 1, traceId);
            const userHash = this._getUserHash();
            const sessionId = store.state.session_id || '';
            const affiliateUrl = `/api/v1/affiliate/click/${encodeURIComponent(item.product_id)}?user_id=${encodeURIComponent(userHash)}&session_id=${encodeURIComponent(sessionId)}&trace_id=${encodeURIComponent(traceId)}`;
            window.open(affiliateUrl, '_blank', 'noopener,noreferrer');
        };
        buyBtn.addEventListener('click', handleAffiliateClick);
        cardEl.addEventListener('click', (e) => {
            if (e.target !== buyBtn) {
                handleAffiliateClick();
            }
        });

        grid.appendChild(cardEl);
    }

    _getUserHash() {
        const key = 'roomai_user_hash';
        let hash = localStorage.getItem(key);
        if (!hash) {
            hash = Date.now().toString(36) + Math.random().toString(36).slice(2);
            localStorage.setItem(key, hash);
        }
        return hash;
    }

    async recordProductClick(productId, position, traceId) {
        const state = store.state;
        const payload = {
            product_id: productId,
            event_type: "click",
            task_id: state.current_task_id || null,
            object_id: null,
            position: position,
            session_id: state.session_id || null,
            trace_id: traceId || null
        };

        console.log("Recording product click feedback:", payload);
        try {
            await fetch('/api/v1/products/feedback', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
        } catch (err) {
            console.error("Failed to record product feedback:", err);
        }
    }

    async recordProductImpression(productId, position) {
        const state = store.state;
        const payload = {
            product_id: productId,
            event_type: "impression",
            task_id: state.current_task_id || null,
            object_id: null,
            position: position,
            session_id: state.session_id || null,
            trace_id: null
        };

        try {
            await fetch('/api/v1/products/feedback', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
        } catch (err) {
            console.error("Failed to record product impression:", err);
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.editorApp = new EditorApp();
});
