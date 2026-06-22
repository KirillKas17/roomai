import { store } from './state.js';

export class ToolManager {
    constructor(editor) {
        this.editor = editor;
        this.tools = {
            'brush': document.getElementById('tool-brush'),
            'erase': document.getElementById('tool-erase'),
            'automask': document.getElementById('tool-automask'),
            'clear': document.getElementById('tool-clear')
        };
        this.init();
    }

    init() {
        Object.entries(this.tools).forEach(([name, btn]) => {
            if (!btn) return;
            btn.addEventListener('click', () => {
                if (name === 'clear') {
                    this.editor.clearMask();
                    return;
                }
                this.setActiveTool(name);
            });
        });

        // Sync with state
        store.subscribe((state) => {
            this.updateUI(state.tool);
        });
    }

    setActiveTool(name) {
        store.setState({ tool: name });
        this.editor.setTool(name);
    }

    updateUI(activeName) {
        Object.entries(this.tools).forEach(([name, btn]) => {
            if (!btn) return;
            if (name === activeName) {
                btn.classList.add('active');
            } else {
                btn.classList.remove('active');
            }
        });
    }
}
