'use client';

import { Home, Edit3, Clock, Sparkles, Settings } from 'lucide-react';
import { useRoomAIStore } from '@/lib/store/useRoomAIStore';

const navItems = [
  { icon: Home, label: 'Home', screen: 'home' as const },
  { icon: Edit3, label: 'Editor', screen: 'editor' as const },
  { icon: Clock, label: 'History', screen: 'history' as const },
  { icon: Sparkles, label: 'AI', screen: 'inspector' as const },
  { icon: Settings, label: 'More', screen: 'settings' as const },
];

export default function BottomNav() {
  const { currentScreen, setScreen } = useRoomAIStore();

  return (
    <div className="absolute bottom-0 left-0 right-0 h-20 bg-zinc-950/90 backdrop-blur-2xl border-t border-zinc-800 z-50">
      <div className="flex items-center justify-around h-full px-4">
        {navItems.map(({ icon: Icon, label, screen }) => (
          <button
            key={screen}
            onClick={() => setScreen(screen)}
            className={`flex flex-col items-center gap-1 transition-all ${currentScreen === screen ? 'text-white scale-110' : 'text-zinc-400'}`}
          >
            <Icon size={24} />
            <span className="text-[10px] font-medium">{label}</span>
          </button>
        ))}
      </div>
    </div>
  );
}