'use client';

import { Sparkles, Play } from 'lucide-react';
import { useRoomAIStore } from '@/lib/store/useRoomAIStore';

export default function HeroSection() {
  const { setScreen } = useRoomAIStore();

  return (
    <div className="max-w-lg">
      <div className="inline-flex items-center gap-2 px-4 py-2 bg-white/5 rounded-full mb-6">
        <div className="w-2 h-2 bg-emerald-500 rounded-full animate-pulse" />
        <span className="text-sm text-emerald-400">Live AI Engine</span>
      </div>

      <h1 className="text-6xl font-semibold leading-tight tracking-tighter mb-6">
        Redesign Any Space<br />
        <span className="bg-gradient-to-r from-blue-400 via-purple-400 to-pink-400 bg-clip-text text-transparent">
          With AI
        </span>
      </h1>

      <p className="text-xl text-zinc-400 mb-10">
        Interior, exterior, commercial and architectural redesign powered by real-time AI orchestration.
      </p>

      <div className="flex flex-wrap gap-4">
        <button
          onClick={() => setScreen('upload')}
          className="px-8 py-4 bg-white text-black rounded-2xl font-medium flex items-center gap-3 hover:scale-105 transition-all active:scale-95"
        >
          <Sparkles size={22} />
          Try Live Demo
        </button>

        <button className="px-8 py-4 border border-white/30 rounded-2xl font-medium flex items-center gap-3 hover:bg-white/5 transition-all">
          <Play size={22} />
          Watch Pipeline
        </button>
      </div>

      <div className="mt-12 flex gap-8 text-sm">
        <div>
          <div className="text-3xl font-semibold">12k+</div>
          <div className="text-zinc-500">Rooms redesigned</div>
        </div>
        <div>
          <div className="text-3xl font-semibold">4.98s</div>
          <div className="text-zinc-500">Avg generation time</div>
        </div>
      </div>
    </div>
  );
}