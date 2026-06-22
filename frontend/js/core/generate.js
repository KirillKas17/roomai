import { store } from './state.js';

export async function runGeneration(editor, callback) {
    const state = store.state;

    if (state.loading) {
        console.warn("Generation already in progress, ignoring duplicate call.");
        return;
    }

    if (!state.image_path) {
        alert("Пожалуйста, сначала загрузите фото комнаты.");
        return;
    }

    const clientMutationId = (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : ('id_' + Date.now().toString(36) + Math.random().toString(36).substring(2, 10));
    store.setState({ loading: true });

    try {
        let maskPath = null;

        // 1. Export Mask if needed
        const maskBase64 = editor.exportMask();
        // Check if mask has content (not just black) - for now simple check
        if (state.selected_object || state.tool === 'brush') {
            const maskBlob = await (await fetch(maskBase64)).blob();
            const maskFile = new File([maskBlob], 'mask.png', { type: 'image/png' });

            const formData = new FormData();
            formData.append('file', maskFile);

            const maskResp = await fetch('/api/v1/upload/mask', {
                method: 'POST',
                body: formData,
                headers: { 'Authorization': `Bearer ${state.access_token || state.user_id}` }
            });
            if (!maskResp.ok) throw new Error("Ошибка загрузки маски");
            const maskData = await maskResp.json();
            maskPath = maskData.path;
        }

        // 2. Queue operation and Commit Session if in point edit mode
        const projectId = state.project_id || "c5668b6a-a2c6-439e-a4cf-dbc2e99db645";

        if (state.point_edit_mode && state.session_id) {
            const opPayload = {
                user_id: state.user_id,
                type: state.intent || "replace_object",
                targets: state.selected_object?.label ? [state.selected_object.label] : [],
                params: {
                    prompt: state.prompt || "",
                    strength: state.strength !== undefined ? state.strength : 0.7
                }
            };

            console.log("Adding operation to session:", opPayload);
            const opResp = await fetch(`/api/v1/sessions/${state.session_id}/operation`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${state.access_token || state.user_id}`
                },
                body: JSON.stringify(opPayload)
            });
            if (!opResp.ok) {
                const opErr = await opResp.json();
                throw new Error(opErr.detail || "Не удалось добавить операцию в сессию");
            }

            console.log("Committing session:", state.session_id);
            const commitResp = await fetch(`/api/v1/sessions/${state.session_id}/commit`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${state.access_token || state.user_id}`
                },
                body: JSON.stringify({
                    image_path: state.image_path,
                    user_id: state.user_id
                })
            });
            if (!commitResp.ok) {
                const commitErr = await commitResp.json();
                throw new Error(commitErr.detail || "Не удалось зафиксировать сессию");
            }

            const task = await commitResp.json();
            console.log("Session committed, task created:", task.id);
            store.setState({ current_task_id: task.id });

            // Re-create new session for next iteration
            try {
                const newSessResp = await fetch('/api/v1/sessions/', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ project_id: projectId })
                });
                if (newSessResp.ok) {
                    const newSessData = await newSessResp.json();
                    store.setState({ session_id: newSessData.session_id, session_clicks: [] });
                    console.log("New session created for next edits:", newSessData.session_id);
                }
            } catch (err) {
                console.error("Failed to recreate session:", err);
            }

            callback(task.id);
            return;
        }

        // 3. Fallback to classic Stateless Task creation for full redesign
        const isPromptMode = document.getElementById('toggle-opt-prompt')?.classList.contains('active');
        const payload = {
            client_mutation_id: clientMutationId,
            project_id: projectId,
            user_id: state.user_id, // Fixed: Pass user_id
            intent: state.intent || "full_redesign",
            style: isPromptMode ? null : (state.style || "scandinavian"),
            prompt: isPromptMode ? (state.prompt || "") : "",
            image_path: state.image_path,
            mask_path: maskPath,
            seed: (state.seed && state.seed !== -1) ? parseInt(state.seed) : -1,
            variants_count: state.variants_count || 1,
            request_analysis: true,
            preserve_geometry: state.preserve_geometry !== undefined ? state.preserve_geometry : true,
            reference_image_path: state.reference_image_path || null,
            params: {
                object_type: state.selected_object?.label,
                developer_mode: state.debug_mode || false,
                ...(state.strength !== undefined && { strength: state.strength })
            }
        };

        console.log("Creating stateless task with payload:", payload);

        const taskResp = await fetch('/api/v1/tasks/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${state.access_token || state.user_id}`
            },
            body: JSON.stringify(payload)
        });

        if (!taskResp.ok) {
            const errData = await taskResp.json();
            console.error("Task creation failed:", errData);
            throw new Error(errData.error?.message || errData.detail || "Не удалось создать задачу");
        }

        const task = await taskResp.json();

        console.log("Task created successfully:", task.id);
        store.setState({ current_task_id: task.id });
        callback(task.id);

    } catch (err) {
        console.error("Generation start failed", err);
        alert("Ошибка: " + err.message);
        store.setState({ loading: false });
    }
}
