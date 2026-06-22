import { store } from './state.js';

export function setupDebugPanel() {
    const debugPanel = document.createElement('div');
    debugPanel.id = 'debug-state-panel';
    debugPanel.style.cssText = `
        position: fixed;
        bottom: 10px;
        right: 10px;
        background: rgba(0,0,0,0.8);
        color: #0f0;
        padding: 10px;
        font-family: monospace;
        font-size: 11px;
        z-index: 9999;
        pointer-events: none;
        max-width: 300px;
        border-radius: 5px;
    `;
    document.body.appendChild(debugPanel);

    store.subscribe((state) => {
        debugPanel.innerHTML = `
            <div>TOOL: ${state.tool}</div>
            <div>MODE: ${state.mode}</div>
            <div>PROMPT: ${state.prompt.substring(0, 20)}...</div>
            <div>IMG: ${state.image_path ? 'YES' : 'NO'}</div>
            <div>LOADING: ${state.loading}</div>
            <div>TASK: ${state.current_task_id || 'NONE'}</div>
        `;
    });
}
