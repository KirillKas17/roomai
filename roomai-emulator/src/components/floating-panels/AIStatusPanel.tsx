'use client';

import { motion } from 'framer-motion';

export default function AIStatusPanel() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="absolute -top-6 -right-6 bg-zinc-900/90 backdrop-blur-xl border border-zinc-700 rounded-3xl p-5 w-72 shadow-2xl"
    >
      <div className="flex items-center gap-3 mb-4">
        <div className="w-3 h-3 bg-emerald-500 rounded-full animate-pulse" />
        <span className="font-medium">AI Engine Online</span>
      </div>
      <div className="text-xs space-y-2 text-zinc-400">
        <div>Model: SDXL Turbo + ControlNet</div>
        <div>Current Pipeline: Inpainting</div>
        <div>GPU Load: 34%</div>
      </div>
    </motion.div>
  );
}