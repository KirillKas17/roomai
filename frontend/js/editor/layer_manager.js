/**
 * LayerManager - Manage layers visibility and stacking.
 */
export class LayerManager {
    constructor() {
        this.layers = {
            original: { visible: true, element: null },
            mask: { visible: true, element: null },
            result: { visible: false, element: null }
        };
    }

    /**
     * @param {string} layerId 
     * @param {HTMLElement} element 
     */
    registerLayer(layerId, element) {
        if (this.layers[layerId]) {
            this.layers[layerId].element = element;
            this.updateVisibility(layerId);
        }
    }

    toggleLayer(layerId) {
        if (this.layers[layerId]) {
            this.layers[layerId].visible = !this.layers[layerId].visible;
            this.updateVisibility(layerId);
        }
    }

    updateVisibility(layerId) {
        const layer = this.layers[layerId];
        if (layer && layer.element) {
            layer.element.style.display = layer.visible ? 'block' : 'none';
        }
    }

    setLayerResult(imageUrl) {
        if (this.layers.result.element) {
            this.layers.result.element.src = imageUrl;
            this.layers.result.visible = true;
            this.updateVisibility('result');
            
            // Optionally hide original/mask when result is ready
            this.layers.original.visible = false;
            this.updateVisibility('original');
            this.layers.mask.visible = false;
            this.updateVisibility('mask');
        }
    }
}
