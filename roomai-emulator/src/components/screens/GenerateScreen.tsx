'use client';

import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import { GenerationClient } from '@/lib/smart-object/generationClient';
import { Sparkles, ArrowLeft } from 'lucide-react';
import { useEffect, useState } from 'react';

export default function GenerateScreen() {
  const { setScreen, uploadedImage, generationState, setGenerationState } = useRoomAIStore();
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (!generationState.jobId || generationState.status === 'completed' || generationState.status === 'failed' || generationState.status === 'cancelled') return;

    const poll = async () => {
      try {
        const status = await GenerationClient.getStatus(generationState.jobId || '');
        setGenerationState({
          status: status.status,
          progress: status.progress,
          jobId: status.taskId,
          resultImageUrl: status.resultImageUrl || null,
          error: status.error || null,
        });
      } catch (error) {
        setLocalError(error instanceof Error ? error.message : 'Не удалось получить статус генерации');
      }
    };

    const timer = window.setTimeout(poll, 1200);
    return () => window.clearTimeout(timer);
  }, [generationState.jobId, generationState.status, setGenerationState]);

  const statusText = generationState.status === 'pending' ? 'Задача создана' :
    generationState.status === 'processing' ? 'Генерация идёт' :
      generationState.status === 'completed' ? 'Готово' :
        generationState.status === 'failed' ? 'Ошибка' : 'Ожидание';

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#050505] p-6">
      <div className="max-w-md w-full space-y-6">
        <div className="flex items-center justify-between">
          <button onClick={() => setScreen('editor')} className="text-white/60 hover:text-white">
            <ArrowLeft className="h-4 w-4" />
          </button>
          <h2 className="text-xl font-bold text-white">Генерация интерьера</h2>
          <div className="text-white/60 h-4 w-4" />
        </div>

        {uploadedImage ? (
          <div className="aspect-video w-full bg-gray-800 rounded-xl overflow-hidden">
            <img src={uploadedImage} alt="Загруженное фото" className="object-cover w-full h-full" />
          </div>
        ) : (
          <div className="aspect-video w-full bg-gray-800 rounded-xl flex items-center justify-center text-white/50">
            Нет загруженного изображения
          </div>
        )}

        <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
          <div className="mb-3 flex items-center justify-between text-sm">
            <span className="text-white/70">{statusText}</span>
            <span className="text-cyan-200">{generationState.progress}%</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-zinc-800">
            <div className="h-full rounded-full bg-gradient-to-r from-cyan-300 to-blue-500 transition-all duration-500" style={{ width: `${generationState.progress}%` }} />
          </div>
          {generationState.jobId && <p className="mt-3 text-[11px] text-zinc-500">Job: {generationState.jobId}</p>}
          {generationState.resultImageUrl && (
            <div className="mt-4 overflow-hidden rounded-xl border border-white/10">
              <img src={generationState.resultImageUrl} alt="Generated room" className="w-full object-cover" />
            </div>
          )}
          {(localError || generationState.error) && <p className="mt-3 text-xs text-red-200">{localError || generationState.error}</p>}
        </div>

        <div className="space-y-4">
          <div className="text-white/70">
            <h3 className="font-semibold mb-2">Стиль интерьера</h3>
            <div className="flex flex-wrap gap-2">
              {['Japandi', 'Scandinavian', 'Minimalist', 'Loft', 'Luxury', 'Warm Modern'].map((style) => (
                <button key={style} className="px-3 py-1.5 bg-gray-700 hover:bg-gray-600 text-white/80 rounded">
                  {style}
                </button>
              ))}
            </div>
          </div>

          <div className="text-white/70">
            <h3 className="font-semibold mb-2">Параметры генерации</h3>
            <div className="grid gap-2">
              <label className="flex items-center text-white/80">
                <input type="checkbox" className="form-checkbox h-4 w-4 text-blue-600" defaultChecked />
                Сохранить пропорции комнаты
              </label>
              <label className="flex items-center text-white/80">
                <input type="checkbox" className="form-checkbox h-4 w-4 text-blue-600" />
                Добавить мебель
              </label>
              <label className="flex items-center text-white/80">
                <input type="checkbox" className="form-checkbox h-4 w-4 text-blue-600" />
                Улучшить освещение
              </label>
            </div>
          </div>

          <button
            className="w-full bg-blue-600 hover:bg-blue-700 text-white font-medium py-2 px-4 rounded disabled:opacity-50 disabled:cursor-not-allowed"
            disabled={!uploadedImage || generationState.status === 'processing' || generationState.status === 'pending'}
          >
            {generationState.status === 'completed' ? 'Готово' : 'Сгенерировать интерьер'}
          </button>
        </div>

        <div className="mt-4 text-sm text-white/60 flex items-center gap-2">
          <Sparkles className="h-4 w-4" />
          Object changes отправлены в generation API
        </div>
      </div>
    </div>
  );
}
