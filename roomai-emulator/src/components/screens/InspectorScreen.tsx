'use client';

import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import { ArrowLeft, Zap } from 'lucide-react';

export default function InspectorScreen() {
  const { setScreen, uploadedImage } = useRoomAIStore();

  const detections = [
    { label: "Living Room", confidence: "0.96" },
    { label: "Sofa", confidence: "0.94" },
    { label: "Coffee Table", confidence: "0.89" },
    { label: "Window", confidence: "0.98" },
    { label: "Floor (Wood)", confidence: "0.91" },
  ];

  return (
    <div className="h-full flex flex-col bg-zinc-950 overflow-auto">
      <div className="p-4 flex items-center justify-between border-b border-zinc-800 sticky top-0 bg-zinc-950 z-10">
        <button onClick={() => setScreen('home')} className="flex items-center gap-2">
          <ArrowLeft size={20} /> AI Inspector
        </button>
        <div className="px-3 py-1 bg-gradient-to-r from-purple-500 to-pink-500 rounded-full text-xs font-medium">PREMIUM</div>
      </div>

      <div className="p-6 space-y-8">
        {uploadedImage && (
          <div className="relative rounded-3xl overflow-hidden border border-zinc-700">
            <img src={uploadedImage} alt="analysis" className="w-full" />
            <div className="absolute inset-0 bg-gradient-to-t from-black/70 to-transparent" />
          </div>
        )}

        <div>
          <h3 className="font-semibold mb-4 flex items-center gap-2">
            <Zap size={20} className="text-yellow-400" /> Object Detection
          </h3>
          <div className="space-y-3">
            {detections.map((item, i) => (
              <div key={i} className="flex justify-between items-center bg-zinc-900 p-4 rounded-2xl">
                <span>{item.label}</span>
                <span className="text-emerald-400 font-mono">{item.confidence}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-zinc-900/70 p-5 rounded-3xl">
          <h4 className="font-medium mb-3">AI Thinking Log</h4>
          <div className="font-mono text-sm text-zinc-400 space-y-2">
            <div>[Scene] Living room detected (0.94)</div>
            <div>[Style] Japandi elements recommended</div>
            <div>[Geometry] Preservation enabled</div>
            <div>[Pipeline] ControlNet + SDXL Turbo</div>
          </div>
        </div>
      </div>
    </div>
  );
}