const API_BASE = '/api/v1';

// Mock project ID for sandbox
const MOCK_PROJECT_ID = 'c5668b6a-a2c6-439e-a4cf-dbc2e99db645';

class StateStore {
    constructor() {
        this.tasks = new Map();
        this.listeners = [];
    }

    updateTask(task) {
        this.tasks.set(task.id, task);
        this.notify(task);
    }

    getTask(taskId) {
        return this.tasks.get(taskId);
    }

    subscribe(listener) {
        this.listeners.push(listener);
    }

    notify(task) {
        this.listeners.forEach(l => l(task));
    }
}

const store = new StateStore();
store.subscribe(task => updateTaskUI(task));

async function processImage() {
    const fileInput = document.getElementById('file-input');
    const promptInput = document.getElementById('prompt-input');

    if (!fileInput.files.length) {
        alert('Please select a file');
        return;
    }

    const prompt = promptInput.value || 'Redesign this room';
    const file = fileInput.files[0];
    const formData = new FormData();
    formData.append('file', file);

    try {
        // 1. Upload file
        const uploadResponse = await fetch(`${API_BASE}/upload/`, {
            method: 'POST',
            body: formData
        });
        if (!uploadResponse.ok) throw new Error('Upload failed');
        const uploadData = await uploadResponse.json();
        const imagePath = uploadData.path;

        // Show preview
        const previewImg = document.getElementById('preview-img');
        previewImg.src = URL.createObjectURL(file);
        previewImg.style.display = 'block';

        // 2. Create task
        const taskPayload = {
            project_id: MOCK_PROJECT_ID,
            prompt: prompt,
            image_path: imagePath,
            variants_count: parseInt(document.getElementById('variants-input')?.value || 1)
        };

        const taskResponse = await fetch(`${API_BASE}/tasks/`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(taskPayload)
        });
        if (!taskResponse.ok) throw new Error('Task creation failed');
        const task = await taskResponse.json();

        console.log('Task created:', task);
        store.updateTask(task);
        addTaskToUI(task);
        listenToTaskStream(task.id);

    } catch (error) {
        console.error('Process failed:', error);
        alert(`Process failed: ${error.message}`);
    }
}

function listenToTaskStream(taskId) {
    const eventSource = new EventSource(`${API_BASE}/tasks/${taskId}/stream`);

    eventSource.addEventListener('update', (event) => {
        const task = JSON.parse(event.data);
        console.log('Task stream update:', task);

        store.updateTask(task);

        if (task.status === 'completed' || task.status === 'failed' || task.status === 'cancelled') {
            eventSource.close();
        }
    });

    eventSource.addEventListener('error', (event) => {
        console.error('SSE Error:', event);
        eventSource.close();
        // Fallback to polling if SSE fails
        pollTask(taskId);
    });
}

function addTaskToUI(task) {
    const container = document.getElementById('tasks-container');
    const taskEl = document.createElement('div');
    taskEl.id = `task-${task.id}`;
    taskEl.className = 'task-item';
    taskEl.innerHTML = `
        <div class="task-info">
            <strong>Task: ${task.type}</strong>
            <span class="status">${task.status}</span>
            <div class="stage">${task.current_stage}</div>
        </div>
        <div class="progress-bar">
            <div class="progress-inner" style="width: 0%"></div>
        </div>
        <div class="error-msg" style="color: red; display: none;"></div>
    `;
    container.prepend(taskEl);
}

function updateTaskUI(task) {
    const taskEl = document.getElementById(`task-${task.id}`);
    if (!taskEl) return;

    taskEl.querySelector('.status').textContent = task.status;
    taskEl.querySelector('.stage').textContent = task.current_stage;

    // Simple progress mapping
    const stages = [
        'idle', 'preprocess', 'prompt_parse', 'prepare_depth', 'mask_prepare',
        'generation', 'postprocess', 'save_results', 'create_version', 'complete'
    ];
    const index = stages.indexOf(task.current_stage);
    const progress = ((index + 1) / stages.length) * 100;

    taskEl.querySelector('.progress-inner').style.width = `${progress}%`;

    if (task.status === 'completed') {
        taskEl.classList.add('completed');
        if (task.result && task.result.image_url) {
            console.log('Task result:', task.result.image_url);
        }
    } else if (task.status === 'failed') {
        taskEl.classList.add('failed');
        const errorEl = taskEl.querySelector('.error-msg');
        errorEl.textContent = task.error || 'Unknown error';
        errorEl.style.display = 'block';
    }
}

async function pollTask(taskId) {
    let delay = 1000;
    const maxDelay = 10000;
    let errorCount = 0;

    const poll = async () => {
        try {
            const response = await fetch(`${API_BASE}/tasks/${taskId}`);
            if (!response.ok) throw new Error('Failed to fetch task');

            const task = await response.json();
            store.updateTask(task);
            errorCount = 0;
            delay = 1000; // Reset delay on success

            if (task.status === 'completed' || task.status === 'failed') {
                return;
            }

            setTimeout(poll, delay);
        } catch (error) {
            console.error('Polling error:', error);
            errorCount++;
            delay = Math.min(delay * 2, maxDelay); // Exponential backoff

            if (errorCount < 5) {
                setTimeout(poll, delay);
            } else {
                console.error('Polling stopped after multiple errors');
            }
        }
    };

    setTimeout(poll, delay);
}

document.getElementById('upload-btn').addEventListener('click', processImage);

console.log('RoomAI App initialized with StateStore');
