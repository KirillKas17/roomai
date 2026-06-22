'use client';

import { useRoomAIStore } from '@/lib/store/useRoomAIStore';

const stylesList = [
  { name: "Japandi", desc: "Minimal + natural harmony", color: "from-emerald-500 to-teal-500" },
  { name: "Scandinavian", desc: "Light, cozy & functional", color: "from-blue-500 to-cyan-500" },
  { name: "Warm Modern", desc: "Soft luxury with curves", color: "from-amber-500 to-orange-500" },
  { name: "Loft", desc: "Industrial raw aesthetics", color: "from-zinc-700 to-stone-800" },
  { name: "Luxury", desc: "High-end elegant details", color: "from-purple-500 to-pink-500" },
  { name: "Cafe Cozy", desc: "Warm inviting atmosphere", color: "from-rose-500 to-amber-500" },
];

export default function StylesScreen() {
  const { setScreen } = useRoomAIStore();

  return (
    <div className="h-full overflow-auto bg-zinc-950 p-6">
      <h2 className="text-2xl font-semibold mb-6">Design Styles</h2>
      
      <div className="grid grid-cols-1 gap-4">
        {stylesList.map((style) => (
          <div
            key={style.name}
            onClick={() => setScreen('editor')}
            className="group bg-zinc-900 rounded-3xl overflow-hidden hover:scale-[1.02] transition-all cursor-pointer"
          >
            <div className={`h-48 bg-gradient-to-br ${style.color} relative`}>
              <div className="absolute inset-0 bg-black/30 group-hover:bg-black/20 transition-colors" />
            </div>
            <div className="p-5">
              <h3 className="font-semibold text-lg">{style.name}</h3>
              <p className="text-zinc-400 text-sm mt-1">{style.desc}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}