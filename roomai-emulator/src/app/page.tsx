'use client';

import PhoneFrame from '@/components/emulator/PhoneFrame';
import HeroSection from '@/components/landing/HeroSection';
import { Toaster } from 'sonner';

export default function Home() {
  return (
    <main className="min-h-screen bg-[#050505] relative overflow-hidden">
      {/* Background */}
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_40%_30%,rgba(59,130,246,0.12),transparent_60%)]" />
      <div className="absolute inset-0 opacity-30 bg-[url('https://grainy-gradients.vercel.app/noise.svg')]" />

      <div className="max-w-7xl mx-auto px-6 pt-16 pb-20 flex flex-col lg:flex-row gap-12 items-center">
        <HeroSection />
        
        <div className="relative flex-shrink-0">
          <PhoneFrame />
        </div>
      </div>

      <Toaster position="top-center" richColors closeButton />
    </main>
  );
}