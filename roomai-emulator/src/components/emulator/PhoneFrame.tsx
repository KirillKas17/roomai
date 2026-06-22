'use client';

import { motion, useMotionValue, useTransform } from 'framer-motion';
import { useRef } from 'react';
import DynamicIsland from './DynamicIsland';
import AppContent from './AppContent';
import AIStatusPanel from '../floating-panels/AIStatusPanel';

export default function PhoneFrame() {
  const phoneRef = useRef<HTMLDivElement>(null);

  const x = useMotionValue(0);
  const y = useMotionValue(0);

  // Плавный 3D tilt эффект
  const rotateX = useTransform(y, [-300, 300], [22, -22]);
  const rotateY = useTransform(x, [-300, 300], [-22, 22]);
  const scale = useTransform(y, [-300, 300], [0.98, 1.02]);

  return (
    <div className="relative flex justify-center items-center">
      {/* Main Phone Container */}
      <motion.div
        ref={phoneRef}
        className="relative w-[375px] h-[760px] bg-black rounded-[60px] p-[11px] phone-frame cursor-grab active:cursor-grabbing"
        style={{
          rotateX,
          rotateY,
          scale,
          transformStyle: "preserve-3d",
        }}
        whileHover={{ scale: 1.015 }}
        whileTap={{ scale: 0.985 }}
        transition={{
          type: "spring",
          stiffness: 280,
          damping: 28,
          mass: 0.8,
        }}
        onMouseMove={(e) => {
          if (!phoneRef.current) return;
          const rect = phoneRef.current.getBoundingClientRect();
          
          const centerX = rect.left + rect.width / 2;
          const centerY = rect.top + rect.height / 2;

          x.set(e.clientX - centerX);
          y.set(e.clientY - centerY);
        }}
        onMouseLeave={() => {
          x.set(0);
          y.set(0);
        }}
      >
        {/* Outer Glass Reflection */}
        <div className="absolute inset-0 bg-gradient-to-br from-white/20 via-white/5 to-transparent rounded-[52px] pointer-events-none z-30" />

        {/* Inner Screen Container */}
        <div className="relative w-full h-full bg-zinc-950 rounded-[48px] overflow-hidden border border-zinc-800 shadow-inner">
          
          {/* Dynamic Island */}
          <DynamicIsland />

          {/* App Content */}
          <AppContent />

          {/* Subtle screen glare */}
          <div className="absolute inset-0 bg-gradient-to-br from-white/10 via-transparent to-transparent pointer-events-none z-20" />
        </div>

        {/* Camera Ring (for realism) */}
        <div className="absolute top-[18px] left-1/2 -translate-x-1/2 w-8 h-8 bg-black rounded-full border border-zinc-700 z-40 flex items-center justify-center">
          <div className="w-5 h-5 bg-zinc-900 rounded-full border border-zinc-700" />
        </div>
      </motion.div>

      {/* Floating Panels around the phone */}
      <AIStatusPanel />
      
      {/* Optional: More floating panels can be added here */}
    </div>
  );
}