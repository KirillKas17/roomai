/**
 * RoomAI Frontend State Manager
 */
export class StateStore {
    constructor() {
        this.state = {
            user_id: this._initUserId(),
            access_token: localStorage.getItem('roomai_access_token'),
            is_pro: false,
            free_generations_left: 0,
            project_id: this._initProjectId(),
            projects: [],
            versions: [],
            image_path: null,
            mask_path: null,
            intent: 'full_redesign',
            style: 'scandinavian',
            prompt: "",
            preserve_geometry: true,
            point_edit_mode: false,
            loading: false,
            debug_mode: false,
            current_task_id: null,
            semantic_objects: [],
            selected_object: null,
            seed: -1,
            variants_count: 1,
            request_analysis: true,
            tool: 'automask'
        };
        this.listeners = [];
    }

    _getCookie(name) {
        if (typeof document === 'undefined') return undefined;
        let matches = document.cookie.match(new RegExp(
            "(?:^|; )" + name.replace(/([\.$?*|{}\(\)\[\]\\\/\+^])/g, '\\$1') + "=([^;]*)"
        ));
        return matches ? decodeURIComponent(matches[1]) : undefined;
    }

    _setCookie(name, value, options = {}) {
        if (typeof document === 'undefined') return;
        options = {
            path: '/',
            ...options
        };
        if (options.expires instanceof Date) {
            options.expires = options.expires.toUTCString();
        }
        let updatedCookie = encodeURIComponent(name) + "=" + encodeURIComponent(value);
        for (let optionKey in options) {
            updatedCookie += "; " + optionKey;
            let optionValue = options[optionKey];
            if (optionValue !== true) {
                updatedCookie += "=" + optionValue;
            }
        }
        document.cookie = updatedCookie;
    }

    _initUserId() {
        let uid = null;
        if (typeof localStorage !== 'undefined') {
            uid = localStorage.getItem('roomai_user_id');
        }
        if (!uid) {
            uid = this._getCookie('roomai_user_id');
        }
        if (!uid) {
            // Use cryptographically strong random values
            if (typeof crypto !== 'undefined' && crypto.randomUUID) {
                uid = 'web_' + crypto.randomUUID();
            } else {
                // Fallback for older browsers
                const array = new Uint32Array(4);
                window.crypto.getRandomValues(array);
                uid = 'web_' + Array.from(array, dec => dec.toString(36)).join('');
            }
        }
        if (typeof localStorage !== 'undefined') {
            localStorage.setItem('roomai_user_id', uid);
        }
        const expires = new Date();
        expires.setFullYear(expires.getFullYear() + 1);
        this._setCookie('roomai_user_id', uid, { expires });
        return uid;
    }

    _initProjectId() {
        let pid = localStorage.getItem('roomai_current_project_id');
        if (!pid) {
            pid = (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : Math.random().toString(36).substring(2, 15);
            localStorage.setItem('roomai_current_project_id', pid);
        }
        return pid;
    }

    async syncAuth() {
        if (this.state.access_token) return this.state.access_token;

        try {
            const resp = await fetch('/api/v1/auth/init', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ user_id: this.state.user_id })
            });
            if (resp.ok) {
                const data = await resp.json();
                this.setState({ access_token: data.access_token });
                localStorage.setItem('roomai_access_token', data.access_token);
                return data.access_token;
            }
        } catch (e) {
            console.error("Auth sync failed", e);
        }
        return null;
    }

    setState(updates) {
        this.state = { ...this.state, ...updates };
        this.notify();
        console.log("State updated:", this.state);
    }

    subscribe(callback) {
        this.listeners.push(callback);
    }

    notify() {
        this.listeners.forEach(callback => callback(this.state));
    }
}

export const store = new StateStore();
