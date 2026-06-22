'use client';

import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import { ArrowLeft, Moon, Bell, Shield, Palette } from 'lucide-react';

export default function SettingsScreen() {
  const { setScreen } = useRoomAIStore();

  return (
    <div className="h-full flex flex-col bg-zinc-950">
      <div className="p-4 border-b border-zinc-800 flex items-center gap-3">
        <button onClick={() => setScreen('home')}>
          <ArrowLeft size={22} />
        </button>
        <h2 className="font-semibold text-xl">Settings</h2>
      </div>

      <div className="flex-1 p-6 space-y-8 overflow-auto">
        {/* Profile */}
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 bg-gradient-to-br from-blue-500 to-purple-600 rounded-2xl" />
          <div>
            <h3 className="font-semibold">Alex Rivera</h3>
            <p className="text-sm text-zinc-500">Pro Plan • Active</p>
          </div>
        </div>

        <div className="space-y-6">
          <div>
            <h4 className="text-zinc-400 text-sm mb-3">PREFERENCES</h4>
            <div className="bg-zinc-900 rounded-3xl p-1">
              {[
                { icon: Moon, label: "Dark Mode", value: "Enabled" },
                { icon: Palette, label: "Default Style", value: "Japandi" },
                { icon: Bell, label: "Notifications", value: "All" },
                { icon: Shield, label: "Geometry Preservation", value: "On" },
              ].map((item, i) => (
                <div key={i} className="flex items-center justify-between px-5 py-4 border-b border-zinc-800 last:border-none">
                  <div className="flex items-center gap-4">
                    <item.icon size={20} />
                    <span>{item.label}</span>
                  </div>
                  <span className="text-emerald-400 text-sm">{item.value}</span>
                </div>
              ))}
            </div>
          </div>

          <button
            onClick={() => setScreen('premium')}
            className="w-full py-4 bg-gradient-to-r from-amber-500 to-yellow-500 text-black rounded-2xl font-semibold"
          >
            Upgrade to Studio Plan
          </button>
        </div>
      </div>
    </div>
  );
}