'use client';

import { Upload, Sparkles, Clock } from 'lucide-react';
import { useRoomAIStore } from '@/lib/store/useRoomAIStore';

export default function HomeScreen() {
  const { setScreen } = useRoomAIStore();

  return (
    <div className="h-full flex flex-col p-6">
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-3xl font-semibold">Good morning, Alex</h1>
          <p className="text-zinc-400">What will we redesign today?</p>
        </div>
        <div className="w-10 h-10 bg-gradient-to-br from-blue-500 to-purple-600 rounded-full" />
      </div>

      {/* Hero Card */}
      <div className="bg-gradient-to-br from-zinc-900 to-zinc-800 rounded-3xl p-6 mb-8">
        <h2 className="text-xl font-medium mb-2">Ready to transform your space?</h2>
        <button
          onClick={() => setScreen('upload')}
          className="w-full bg-white text-black py-4 rounded-2xl font-medium flex items-center justify-center gap-2 hover:scale-105 transition-transform"
        >
          <Upload size={20} />
          Upload Room Photo
        </button>
      </div>

      {/* Quick Styles */}
      <div className="grid grid-cols-2 gap-4">
        {['Japandi', 'Scandinavian', 'Loft', 'Warm Modern'].map((style) => (
          <div
            key={style}
            className="bg-zinc-900 rounded-2xl p-4 cursor-pointer hover:bg-zinc-800 transition-colors"
          >
            <div className="h-32 bg-zinc-800 rounded-xl mb-3" />
            <p className="font-medium">{style}</p>
          </div>
        ))}
      </div>
    </div>
  );
}