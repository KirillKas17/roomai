/**
 * CompareSlider - A slider component to compare two images.
 */
export class CompareSlider {
    /**
     * @param {HTMLElement} container 
     * @param {string} beforeUrl 
     * @param {string} afterUrl 
     */
    constructor(container, beforeUrl, afterUrl) {
        this.container = container;
        this.beforeUrl = beforeUrl;
        this.afterUrl = afterUrl;
        
        this.init();
    }

    init() {
        this.container.innerHTML = `
            <div class="compare-slider">
                <div class="compare-item compare-after">
                    <img src="${this.afterUrl}" alt="After">
                </div>
                <div class="compare-item compare-before">
                    <img src="${this.beforeUrl}" alt="Before">
                </div>
                <input type="range" min="0" max="100" value="50" class="compare-range">
                <div class="compare-handle"></div>
            </div>
        `;

        this.slider = this.container.querySelector('.compare-range');
        this.beforeImgContainer = this.container.querySelector('.compare-before');
        this.handle = this.container.querySelector('.compare-handle');

        this.slider.addEventListener('input', (e) => {
            const value = e.target.value;
            this.beforeImgContainer.style.clipPath = `inset(0 ${100 - value}% 0 0)`;
            this.handle.style.left = `${value}%`;
        });

        // Initial clip
        this.beforeImgContainer.style.clipPath = `inset(0 50% 0 0)`;
        this.handle.style.left = `50%`;
    }

    updateImages(beforeUrl, afterUrl) {
        this.beforeUrl = beforeUrl;
        this.afterUrl = afterUrl;
        this.init();
    }
}
