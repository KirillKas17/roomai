'use client';

export default function DynamicIsland() {
  return (
    <div className="absolute top-3 left-1/2 -translate-x-1/2 w-36 h-7 bg-black rounded-full z-50 flex items-center justify-center">
      <div className="w-24 h-4 bg-zinc-900 rounded-full relative">
        <div className="absolute top-1 left-1/2 -translate-x-1/2 w-5 h-1 bg-zinc-700 rounded-full" />
      </div>
    </div>
  );
}