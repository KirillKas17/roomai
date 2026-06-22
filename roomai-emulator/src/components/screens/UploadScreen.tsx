'use client';

import { Upload, Image as ImageIcon } from 'lucide-react';
import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import { useState } from 'react';

export default function UploadScreen() {
  const { setScreen, setUploadedImage } = useRoomAIStore();
  const [isDragging, setIsDragging] = useState(false);

  const handleFile = (file: File) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      setUploadedImage(e.target?.result as string);
      setScreen('editor');
    };
    reader.readAsDataURL(file);
  };

  return (
    <div className="h-full p-6 flex flex-col">
      <h2 className="text-2xl font-semibold mb-2">Upload Room</h2>
      <p className="text-zinc-400 mb-8">Take or upload a photo of your space</p>

      <div
        className={`border-2 border-dashed rounded-3xl h-80 flex flex-col items-center justify-center transition-all ${isDragging ? 'border-blue-500 bg-blue-500/10' : 'border-zinc-700'}`}
        onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          if (e.dataTransfer.files[0]) handleFile(e.dataTransfer.files[0]);
        }}
      >
        <Upload size={48} className="mb-4 text-zinc-400" />
        <p className="text-lg font-medium">Drop image here</p>
        <p className="text-sm text-zinc-500 mt-2">or</p>
        <label className="mt-4 px-6 py-3 bg-white text-black rounded-2xl cursor-pointer hover:bg-zinc-200 transition">
          Choose from device
          <input type="file" className="hidden" accept="image/*" onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])} />
        </label>
      </div>

      <button
        onClick={() => setScreen('home')}
        className="mt-auto text-zinc-400 hover:text-white transition"
      >
        ← Back
      </button>
    </div>
  );
}