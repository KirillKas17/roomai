'use client';

import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import { useState } from 'react';

export default function LoginScreen() {
  const { setScreen } = useRoomAIStore();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const handleLogin = (e: React.FormEvent) => {
    e.preventDefault();
    setScreen('home');
  };

  return (
    <div 
      className="relative h-full w-full flex flex-col justify-between p-6 bg-cover bg-center text-white"
      style={{ backgroundImage: "url('/backgroundlogin.png')" }}
    >
      {/* Dark overlay for readability */}
      <div className="absolute inset-0 bg-black/60 backdrop-blur-[2px] z-0" />

      {/* Header / Logo */}
      <div className="relative z-10 flex flex-col items-center pt-12">
        <div className="flex items-center gap-2 mb-2">
          {/* Custom SVG Sparkle instead of emoji */}
          <svg className="w-8 h-8 text-indigo-400 animate-pulse" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 3v4M3 5h4M6 17v4m-2-2h4m5-16l2.286 6.857L21 12l-5.714 2.143L13 21l-2.286-6.857L5 12l5.714-2.143L13 3z" />
          </svg>
          <span className="text-3xl tracking-tight text-white font-bold whitespace-nowrap" style={{ fontFamily: "'Wiitendo U', 'Wiitendo U Medium', 'Inter', sans-serif", fontWeight: 500 }}>
            RoomAI
          </span>
        </div>
        <p className="text-zinc-300 text-sm text-center font-normal" style={{ fontFamily: "'Inter', sans-serif", fontWeight: 400 }}>
          ИИ-дизайн интерьеров в один клик
        </p>
      </div>

      {/* Login Form */}
      <div className="relative z-10 w-full bg-zinc-950/80 border border-zinc-800/80 backdrop-blur-xl rounded-3xl p-6 shadow-2xl">
        <h3 className="text-xl text-center mb-6 text-white font-semibold" style={{ fontFamily: "'Inter', sans-serif", fontWeight: 600 }}>
          Авторизация
        </h3>
        
        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label className="block text-xs text-zinc-400 mb-1 font-medium" style={{ fontFamily: "'Inter', sans-serif", fontWeight: 500 }}>
              Email или Телефон
            </label>
            <input
              type="text"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@domain.com"
              className="w-full bg-zinc-900/90 border border-zinc-800 rounded-xl px-4 py-3 text-sm focus:outline-none focus:border-indigo-500 text-white font-normal"
              style={{ fontFamily: "'Inter', sans-serif", fontWeight: 400 }}
            />
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1 font-medium" style={{ fontFamily: "'Inter', sans-serif", fontWeight: 500 }}>
              Пароль
            </label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full bg-zinc-900/90 border border-zinc-800 rounded-xl px-4 py-3 text-sm focus:outline-none focus:border-indigo-500 text-white font-normal"
              style={{ fontFamily: "'Inter', sans-serif", fontWeight: 400 }}
            />
          </div>

          <div className="flex justify-between items-center text-xs text-zinc-400 pt-1">
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" className="rounded bg-zinc-900 border-zinc-800 text-indigo-500 focus:ring-0" />
              <span>Запомнить меня</span>
            </label>
            <a href="#" className="hover:text-indigo-400 transition">Забыли пароль?</a>
          </div>

          <button
            type="submit"
            className="w-full bg-indigo-600 hover:bg-indigo-500 active:scale-[0.98] text-white py-3.5 rounded-xl font-medium transition shadow-lg shadow-indigo-600/30 mt-2"
            style={{ fontFamily: "'Inter', sans-serif", fontWeight: 500 }}
          >
            Войти
          </button>
        </form>

        <div className="relative flex py-4 items-center">
          <div className="flex-grow border-t border-zinc-800"></div>
          <span className="flex-shrink mx-4 text-zinc-500 text-xs font-normal">или</span>
          <div className="flex-grow border-t border-zinc-800"></div>
        </div>

        <button
          type="button"
          onClick={() => setScreen('home')}
          className="w-full bg-zinc-900 hover:bg-zinc-850 active:scale-[0.98] border border-zinc-800 text-white py-3 rounded-xl font-medium transition flex items-center justify-center gap-2"
          style={{ fontFamily: "'Inter', sans-serif", fontWeight: 500 }}
        >
          {/* Custom Google Icon */}
          <svg className="w-4 h-4" viewBox="0 0 24 24" fill="currentColor">
            <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
            <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
            <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" fill="#FBBC05"/>
            <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" fill="#EA4335"/>
          </svg>
          Войти с Google
        </button>
      </div>

      {/* Footer text */}
      <div className="relative z-10 text-center pb-6">
        <p className="text-zinc-500 text-xs font-normal" style={{ fontFamily: "'Inter', sans-serif", fontWeight: 400 }}>
          Нет аккаунта? <a href="#" className="text-indigo-400 hover:text-indigo-300 font-medium">Создать аккаунт</a>
        </p>
      </div>
    </div>
  );
}
