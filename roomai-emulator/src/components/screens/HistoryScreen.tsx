'use client';

import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import { Clock, Heart, Search } from 'lucide-react';
import { useState } from 'react';

const mockHistory = [
  { id: 1, prompt: "Japandi living room with warm lighting", date: "2 hours ago", image: "https://picsum.photos/id/1015/400/300" },
  { id: 2, prompt: "Modern minimalist kitchen renovation", date: "Yesterday", image: "https://picsum.photos/id/106/400/300" },
  { id: 3, prompt: "Cozy cafe interior redesign", date: "3 days ago", image: "https://picsum.photos/id/201/400/300" },
];

export default function HistoryScreen() {
  const { setScreen } = useRoomAIStore();
  const [search, setSearch] = useState("");

  return (
    <div className="h-full flex flex-col bg-zinc-950">
      <div className="p-4 border-b border-zinc-800">
        <div className="relative">
          <Search className="absolute left-4 top-3.5 text-zinc-500" size={20} />
          <input
            type="text"
            placeholder="Search generations..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-zinc-900 pl-11 py-3 rounded-2xl text-sm focus:outline-none"
          />
        </div>
      </div>

      <div className="flex-1 overflow-auto p-4 space-y-4">
        {mockHistory.map((item) => (
          <div
            key={item.id}
            onClick={() => setScreen('compare')}
            className="bg-zinc-900 rounded-3xl overflow-hidden cursor-pointer hover:scale-[1.02] transition-all active:scale-95"
          >
            <img src={item.image} alt="" className="w-full h-52 object-cover" />
            <div className="p-4">
              <p className="line-clamp-2 text-sm mb-2">{item.prompt}</p>
              <div className="flex justify-between text-xs text-zinc-500">
                <span>{item.date}</span>
                <Heart size={16} className="text-rose-500" />
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}