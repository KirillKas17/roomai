'use client';

import { useEffect, useState } from 'react';
import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import { simulateAIPipeline } from '@/lib/ai-simulation';
import { ArrowLeft, CheckCircle } from 'lucide-react';

export default function GenerateScreen() {
  const { setScreen, uploadedImage } = useRoomAIStore();
  const [logs, setLogs] = useState<string[]>([]);
  const [phase, setPhase] = useState(0);
  const [progress, setProgress] = useState(0);
  const [isComplete, setIsComplete] = useState(false);

  useEffect(() => {
    simulateAIPipeline(
      (msg) => setLogs(prev => [...prev, msg]),
      (p) => {
        setPhase(p);
        setProgress(Math.round(((p + 1) / 9) * 100));
      }
    );

    const timer = setTimeout(() => {
      setIsComplete(true);
    }, 4200);

    return () => clearTimeout(timer);
  }, []);

  return (
    <div className="h-full flex flex-col bg-zinc-950">
      <div className="p-4 flex items-center justify-between border-b border-zinc-800">
        <button onClick={() => setScreen('editor')} className="flex items-center gap-2 text-zinc-400">
          <ArrowLeft size={20} /> Back
        </button>
        <h3 className="font-semibold">AI Generation</h3>
      </div>

      <div className="flex-1 p-6 overflow-auto">
        {uploadedImage && (
          <div className="mb-8 rounded-3xl overflow-hidden border border-zinc-800">
            <img src={uploadedImage} alt="original" className="w-full" />
          </div>
        )}

        <div className="space-y-6">
          <h2 className="text-xl font-semibold">Processing your room...</h2>

          {/* Progress */}
          <div className="h-2 bg-zinc-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-blue-500 to-purple-600 transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>

          {/* Pipeline Steps */}
          <div className="space-y-4">
            {logs.map((log, i) => (
              <div key={i} className="flex gap-3 items-start">
                <div className="mt-1">
                  {i < phase ? (
                    <CheckCircle className="text-emerald-500" size={18} />
                  ) : (
                    <div className="w-4 h-4 border-2 border-zinc-600 border-t-blue-500 rounded-full animate-spin" />
                  )}
                </div>
                <div className="text-sm text-zinc-300 font-mono">{log}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {isComplete && (
        <div className="p-6 border-t border-zinc-800">
          <button
            onClick={() => setScreen('compare')}
            className="w-full py-4 bg-white text-black rounded-2xl font-semibold text-lg"
          >
            View Result →
          </button>
        </div>
      )}
    </div>
  );
}