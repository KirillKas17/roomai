'use client';

import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import { ArrowLeft, Download, Share2, Edit3 } from 'lucide-react';
import { useState } from 'react';

export default function CompareScreen() {
  const { uploadedImage, generatedImage, setScreen } = useRoomAIStore();
  const [sliderPosition, setSliderPosition] = useState(50);

  // Для демо используем одно и то же изображение (в реальности будет другое)
  const before = uploadedImage || "https://picsum.photos/id/1015/800/1000";
  const after = generatedImage || "https://picsum.photos/id/1016/800/1000";

  return (
    <div className="h-full flex flex-col bg-zinc-950">
      <div className="p-4 flex items-center justify-between border-b border-zinc-800">
        <button onClick={() => setScreen('generate')} className="flex items-center gap-2">
          <ArrowLeft size={20} /> Back
        </button>
        <h3 className="font-semibold">Before & After</h3>
      </div>

      <div className="flex-1 relative overflow-hidden">
        <div className="absolute inset-0 flex">
          {/* Before */}
          <div className="relative flex-1 overflow-hidden" style={{ width: `${sliderPosition}%` }}>
            <img src={before} alt="before" className="absolute inset-0 w-full h-full object-cover" />
            <div className="absolute top-4 left-4 bg-black/70 px-3 py-1 rounded-full text-xs">Before</div>
          </div>

          {/* After */}
          <div className="relative flex-1 overflow-hidden">
            <img src={after} alt="after" className="absolute inset-0 w-full h-full object-cover" />
            <div className="absolute top-4 right-4 bg-black/70 px-3 py-1 rounded-full text-xs">After</div>
          </div>

          {/* Slider */}
          <div
            className="absolute top-0 bottom-0 w-1 bg-white cursor-col-resize"
            style={{ left: `${sliderPosition}%` }}
            onPointerDown={(e) => {
              const moveHandler = (moveEvent: PointerEvent) => {
                const rect = e.currentTarget.parentElement!.getBoundingClientRect();
                const pos = ((moveEvent.clientX - rect.left) / rect.width) * 100;
                setSliderPosition(Math.max(0, Math.min(100, pos)));
              };
              window.addEventListener('pointermove', moveHandler);
              window.addEventListener('pointerup', () => window.removeEventListener('pointermove', moveHandler), { once: true });
            }}
          >
            <div className="absolute -top-3 left-1/2 -translate-x-1/2 w-8 h-8 bg-white rounded-full shadow-xl flex items-center justify-center">
              <div className="w-1 h-6 bg-zinc-900 rounded" />
            </div>
          </div>
        </div>
      </div>

      <div className="p-6 border-t border-zinc-800 flex gap-3">
        <button className="flex-1 py-4 bg-zinc-800 rounded-2xl flex items-center justify-center gap-2">
          <Download size={20} /> Download
        </button>
        <button className="flex-1 py-4 bg-zinc-800 rounded-2xl flex items-center justify-center gap-2">
          <Share2 size={20} /> Share
        </button>
        <button 
          onClick={() => setScreen('editor')}
          className="flex-1 py-4 bg-white text-black rounded-2xl flex items-center justify-center gap-2 font-semibold"
        >
          <Edit3 size={20} /> Edit Again
        </button>
      </div>
    </div>
  );
}