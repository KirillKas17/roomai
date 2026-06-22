/**
 * CanvasEditor - Handle HTML5 Canvas masking operations.
 */
export class CanvasEditor {
    /**
     * @param {HTMLCanvasElement} canvas
     * @param {Object} options
     */
    constructor(canvas, options = {}) {
        this.canvas = canvas;
        this.ctx = canvas.getContext('2d');
        this.baseImage = null;
        
        this.tool = 'automask'; // 'automask', 'brush', 'erase'
        this.brushSize = options.brushSize || 20;
        this.opacity = options.opacity || 0.5;
        this.color = options.color || '#ff0000';
        
        this.isDrawing = false;
        this.lastX = 0;
        this.lastY = 0;
        this.svgPath = null;

        // Offscreen canvas for actual mask
        this.maskCanvas = document.createElement('canvas');
        this.maskCtx = this.maskCanvas.getContext('2d');

        this._initEvents();
    }

    _initEvents() {
        this.canvas.addEventListener('mousedown', this.startDrawing.bind(this));
        this.canvas.addEventListener('mousemove', this.draw.bind(this));
        this.canvas.addEventListener('mouseup', this.stopDrawing.bind(this));
        this.canvas.addEventListener('mouseout', this.stopDrawing.bind(this));
        this.canvas.addEventListener('click', this.handleClick.bind(this));

        // Touch support for mobile devices
        this.canvas.addEventListener('touchstart', this.handleTouchStart.bind(this), { passive: false });
        this.canvas.addEventListener('touchmove', this.handleTouchMove.bind(this), { passive: false });
        this.canvas.addEventListener('touchend', this.handleTouchEnd.bind(this), { passive: false });
        this.canvas.addEventListener('touchcancel', this.stopDrawing.bind(this));
    }

    handleClick(e) {
        if (this.tool === 'automask') {
            const [x, y] = this._getCoordinates(e);
            this.onSAMClick && this.onSAMClick(Math.round(x), Math.round(y));
        }
    }

    _getTouchCoordinates(e) {
        if (!e.touches.length) return [0, 0];
        const touch = e.touches[0];
        const rect = this.canvas.getBoundingClientRect();
        const scaleX = this.canvas.width / rect.width;
        const scaleY = this.canvas.height / rect.height;
        return [
            (touch.clientX - rect.left) * scaleX,
            (touch.clientY - rect.top) * scaleY
        ];
    }

    handleTouchStart(e) {
        if (this.tool === 'automask') return;
        e.preventDefault();
        this.isDrawing = true;
        [this.lastX, this.lastY] = this._getTouchCoordinates(e);
    }

    handleTouchMove(e) {
        if (!this.isDrawing || this.tool === 'automask') return;
        e.preventDefault();
        const [x, y] = this._getTouchCoordinates(e);

        this.maskCtx.lineJoin = 'round';
        this.maskCtx.lineCap = 'round';
        this.maskCtx.lineWidth = this.brushSize;

        if (this.tool === 'brush') {
            this.maskCtx.globalCompositeOperation = 'source-over';
            this.maskCtx.strokeStyle = '#ffffff';
        } else {
            this.maskCtx.globalCompositeOperation = 'destination-out';
        }

        this.maskCtx.beginPath();
        this.maskCtx.moveTo(this.lastX, this.lastY);
        this.maskCtx.lineTo(x, y);
        this.maskCtx.stroke();

        [this.lastX, this.lastY] = [x, y];
        this.render();
    }

    handleTouchEnd(e) {
        if (this.tool === 'automask') {
            if (e.changedTouches.length) {
                e.preventDefault();
                const touch = e.changedTouches[0];
                const rect = this.canvas.getBoundingClientRect();
                const scaleX = this.canvas.width / rect.width;
                const scaleY = this.canvas.height / rect.height;
                const x = (touch.clientX - rect.left) * scaleX;
                const y = (touch.clientY - rect.top) * scaleY;
                this.onSAMClick && this.onSAMClick(Math.round(x), Math.round(y));
            }
        }
        this.isDrawing = false;
    }

    /**
     * Set a mask from an external image (e.g. SAM result)
     * @param {string} base64Mask 
     */
    async setMask(base64Mask) {
        this.svgPath = null;
        const img = new Image();
        img.src = base64Mask;
        await img.decode();
        
        // We want to extract the white parts and put them in maskCtx
        const tempCanvas = document.createElement('canvas');
        tempCanvas.width = this.canvas.width;
        tempCanvas.height = this.canvas.height;
        const tempCtx = tempCanvas.getContext('2d');
        tempCtx.drawImage(img, 0, 0, this.canvas.width, this.canvas.height);
        
        const imageData = tempCtx.getImageData(0, 0, tempCanvas.width, tempCanvas.height);
        const data = imageData.data;
        
        // Convert white to solid red overlay (or whatever color we want)
        // Actually, maskCanvas should just store the shape.
        this.maskCtx.clearRect(0, 0, this.maskCanvas.width, this.maskCanvas.height);
        this.maskCtx.drawImage(img, 0, 0, this.maskCanvas.width, this.maskCanvas.height);
        
        this.render();
    }

    /**
     * Sets the smoothed vector SVG path overlay
     * @param {string} svgPath
     */
    setSvgPath(svgPath) {
        this.svgPath = svgPath;
        const overlaySvg = document.getElementById('selection-svg-overlay');
        const pathEl = document.getElementById('selection-svg-path');
        if (overlaySvg && pathEl) {
            if (svgPath) {
                overlaySvg.setAttribute('viewBox', `0 0 ${this.canvas.width} ${this.canvas.height}`);
                pathEl.setAttribute('d', svgPath);
                overlaySvg.style.display = 'block';
            } else {
                pathEl.setAttribute('d', '');
                overlaySvg.style.display = 'none';
            }
        }
        this.render();
    }

    /**
     * Load image into canvas and resize
     * @param {HTMLImageElement} img 
     */
    loadImage(img) {
        this.baseImage = img;
        this.canvas.width = img.naturalWidth;
        this.canvas.height = img.naturalHeight;
        this.maskCanvas.width = img.naturalWidth;
        this.maskCanvas.height = img.naturalHeight;
        
        // Ensure SVG overlay is reset when loading a new image
        this.setSvgPath(null);
        this.render();
    }

    startDrawing(e) {
        this.isDrawing = true;
        [this.lastX, this.lastY] = this._getCoordinates(e);
    }

    draw(e) {
        if (!this.isDrawing) return;
        
        const [x, y] = this._getCoordinates(e);
        
        this.maskCtx.lineJoin = 'round';
        this.maskCtx.lineCap = 'round';
        this.maskCtx.lineWidth = this.brushSize;
        
        if (this.tool === 'brush') {
            this.maskCtx.globalCompositeOperation = 'source-over';
            this.maskCtx.strokeStyle = '#ffffff'; // Mask is white on black or alpha
        } else {
            this.maskCtx.globalCompositeOperation = 'destination-out';
        }

        this.maskCtx.beginPath();
        this.maskCtx.moveTo(this.lastX, this.lastY);
        this.maskCtx.lineTo(x, y);
        this.maskCtx.stroke();

        [this.lastX, this.lastY] = [x, y];
        this.render();
    }

    stopDrawing() {
        this.isDrawing = false;
    }

    _getCoordinates(e) {
        const rect = this.canvas.getBoundingClientRect();
        const scaleX = this.canvas.width / rect.width;
        const scaleY = this.canvas.height / rect.height;
        return [
            (e.clientX - rect.left) * scaleX,
            (e.clientY - rect.top) * scaleY
        ];
    }

    setTool(tool) {
        this.tool = tool;
        if (tool === 'brush' || tool === 'erase') {
            this.canvas.style.touchAction = 'none';
        } else {
            this.canvas.style.touchAction = 'auto';
        }
    }

    setBrushSize(size) {
        this.brushSize = size;
    }

    setOpacity(opacity) {
        this.opacity = opacity;
        this.render();
    }

    clearMask() {
        this.maskCtx.clearRect(0, 0, this.maskCanvas.width, this.maskCanvas.height);
        this.svgPath = null;
        const overlaySvg = document.getElementById('selection-svg-overlay');
        const pathEl = document.getElementById('selection-svg-path');
        if (overlaySvg && pathEl) {
            pathEl.setAttribute('d', '');
            overlaySvg.style.display = 'none';
        }
        this.render();
    }

    render() {
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        
        // Draw original image
        if (this.baseImage) {
            this.ctx.drawImage(this.baseImage, 0, 0);
        }

        // Draw mask overlay (only if vector selection is not active)
        if (!this.svgPath) {
            this.ctx.globalAlpha = this.opacity;
            this.ctx.drawImage(this.maskCanvas, 0, 0);
            this.ctx.globalAlpha = 1.0;
        }
    }

    /**
     * Export mask as Base64 PNG
     * @returns {string}
     */
    exportMask() {
        const tempCanvas = document.createElement('canvas');
        tempCanvas.width = this.canvas.width;
        tempCanvas.height = this.canvas.height;
        const tempCtx = tempCanvas.getContext('2d');

        // Fill black
        tempCtx.fillStyle = '#000000';
        tempCtx.fillRect(0, 0, tempCanvas.width, tempCanvas.height);

        // Draw mask in white
        tempCtx.drawImage(this.maskCanvas, 0, 0);

        return tempCanvas.toDataURL('image/png');
    }
}
