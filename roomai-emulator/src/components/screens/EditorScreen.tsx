'use client';

import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import { GenerationClient } from '@/lib/smart-object/generationClient';
import { visionProvider } from '@/lib/smart-object/visionProvider';
import type { ObjectChange, SmartObject } from '@/lib/smart-object/types';
import {
  ArrowLeft,
  Bed,
  CheckCircle2,
  Circle,
  CircleDot,
  Flower,
  Image as ImageIcon,
  Lamp,
  MessageSquare,
  Palette,
  Plus,
  RotateCcw,
  Send,
  Sparkles,
  Sun,
  Trash2,
  Tv,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useState, type ComponentType, type PointerEvent } from 'react';
import type { LucideProps } from 'lucide-react';

type SmartMode = 'idle' | 'analyzing' | 'active';
type ActionMode = 'replace' | 'color' | 'request' | null;
type MarkerPoint = { x: number; y: number };
type ColorOption = { label: string; value: string };

const analysisSteps = [
  'Определяем мебель',
  'Находим элементы декора',
  'Анализируем освещение',
  'Строим карту объектов',
];

const objectIcons: Record<string, ComponentType<LucideProps>> = {
  bed: Bed,
  sofa: Bed,
  chair: CircleDot,
  armchair: CircleDot,
  nightstand: CircleDot,
  table: CircleDot,
  desk: CircleDot,
  cabinet: CircleDot,
  dresser: CircleDot,
  lamp: Lamp,
  'floor lamp': Lamp,
  curtain: CircleDot,
  curtains: CircleDot,
  blind: CircleDot,
  window: Sun,
  door: CircleDot,
  plant: Flower,
  painting: ImageIcon,
  artwork: ImageIcon,
  mirror: CircleDot,
  rug: Circle,
  tv: Tv,
  television: Tv,
  bookshelf: CircleDot,
  custom: CircleDot,
};

const colorOptions: ColorOption[] = [
  { label: 'Графитовый', value: '#3f3f46' },
  { label: 'Тёплый белый', value: '#f8fafc' },
  { label: 'Оливковый', value: '#64748b' },
  { label: 'Золотой', value: '#d4af37' },
  { label: 'Графит', value: '#18181b' },
  { label: 'Бежевый', value: '#d6c3a5' },
  { label: 'Синий', value: '#2563eb' },
  { label: 'Терракота', value: '#b45309' },
];

function clamp(value: number, min: number, max: number) {
  return Math.max(min, Math.min(max, value));
}

function createId() {
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function getReplacementOptions(object: SmartObject) {
  if (object.type === 'bed' || object.type === 'sofa') return ['Современная кровать', 'Кровать с мягким изголовьем', 'Минималистичная кровать'];
  if (object.type === 'curtain' || object.type === 'curtains' || object.type === 'blind') return ['Льняные шторы', 'Плотные шторы', 'Лёгкие воздушные шторы'];
  if (object.type === 'nightstand' || object.type === 'table' || object.type === 'desk') return ['Минималистичная тумба', 'Тумба из дерева', 'Парящая тумба'];
  if (object.type === 'lamp' || object.type === 'floor lamp') return ['Подвесной светильник', 'Настольная лампа', 'Архитектурная подсветка'];
  if (object.type === 'plant') return ['Крупное растение', 'Мини-сад', 'Сухая композиция'];
  if (object.type === 'painting' || object.type === 'artwork') return ['Абстрактная картина', 'Чёрно-белая графика', 'Тёплая акварель'];
  if (object.type === 'window' || object.type === 'door') return ['Панорамное окно', 'Окно с деревянной рамой', 'Окно с мягким светом'];
  if (object.type === 'rug') return ['Шерстяной ковёр', 'Круглый ковёр', 'Ковер в скандинавском стиле'];
  if (object.type === 'tv' || object.type === 'television') return ['Тонкий телевизор', 'Арт-панель вместо ТВ', 'Медиазона'];
  if (object.type === 'mirror') return ['Круглое зеркало', 'Зеркало в раме', 'Высокое напольное зеркало'];
  return ['Современная версия', 'Более лёгкая версия', 'Премиальная версия'];
}

function formatError(error: unknown) {
  if (error instanceof Error) return error.message;
  return 'Сервис временно недоступен';
}

export default function EditorScreen() {
  const { uploadedImage, setScreen, startGeneration, setGenerationState } = useRoomAIStore();
  const [smartMode, setSmartMode] = useState<SmartMode>('idle');
  const [objects, setObjects] = useState<SmartObject[]>([]);
  const [selectedObjectIds, setSelectedObjectIds] = useState<string[]>([]);
  const [hoveredObjectId, setHoveredObjectId] = useState<string | null>(null);
  const [actionMode, setActionMode] = useState<ActionMode>(null);
  const [isAddingObject, setIsAddingObject] = useState(false);
  const [markerPoint, setMarkerPoint] = useState<MarkerPoint | null>(null);
  const [manualStatus, setManualStatus] = useState<'idle' | 'building' | 'ready'>('idle');
  const [analysisStep, setAnalysisStep] = useState(0);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [generationError, setGenerationError] = useState<string | null>(null);
  const [prompt, setPrompt] = useState('');
  const [customPrompt, setCustomPrompt] = useState('');
  const [changes, setChanges] = useState<ObjectChange[]>([]);

  const selectedObjects = useMemo(() => objects.filter((object) => selectedObjectIds.includes(object.id)), [objects, selectedObjectIds]);
  const selectedObject = selectedObjects[0] || null;

  useEffect(() => {
    if (smartMode !== 'analyzing') return undefined;
    const timer = window.setInterval(() => {
      setAnalysisStep((step) => Math.min(step + 1, analysisSteps.length));
    }, 720);

    return () => window.clearInterval(timer);
  }, [smartMode]);

  const addChange = (change: ObjectChange) => {
    setChanges((current) => {
      if (current.some((item) => item.objectId === change.objectId && item.action === change.action && item.prompt === change.prompt && item.color === change.color)) {
        return current;
      }
      return [...current, change];
    });
  };

  const handleStartSmartEdit = async () => {
    if (!uploadedImage) return;

    setSmartMode('analyzing');
    setAnalysisStep(0);
    setAnalysisError(null);
    setGenerationError(null);

    try {
      const registry = await visionProvider.analyzeRoom(uploadedImage);
      setObjects(registry);
      setSmartMode(registry.length ? 'active' : 'idle');
      setAnalysisStep(analysisSteps.length);
      if (!registry.length) {
        setAnalysisError('Объекты не найдены. Добавьте объект вручную.');
      }
    } catch (error) {
      setAnalysisError(formatError(error));
      setSmartMode('idle');
    }
  };

  const handleGenerate = async () => {
    if (!uploadedImage) return;

    setGenerationError(null);
    setGenerationState({ status: 'pending', progress: 0 });

    try {
      const imageId = await GenerationClient.uploadImage(uploadedImage);
      const job = await GenerationClient.buildAndStart(imageId, objects, changes, prompt);
      setGenerationState({
        status: job.status,
        progress: job.progress,
        jobId: job.taskId,
        resultImageUrl: job.resultImageUrl || null,
        error: job.error || null,
      });
      startGeneration();
      setScreen('generate');
    } catch (error) {
      const message = formatError(error);
      setGenerationError(message);
      setGenerationState({ status: 'failed', progress: 0, error: message });
    }
  };

  const handleDeleteObject = () => {
    if (!selectedObject) return;
    addChange({
      id: createId(),
      objectId: selectedObject.id,
      action: 'delete',
      prompt: 'Удалить выбранный объект и восстановить фон комнаты.',
    });
    setSelectedObjectIds([]);
    setActionMode(null);
  };

  const handleColorSelect = (color: ColorOption) => {
    if (!selectedObject) return;
    addChange({
      id: createId(),
      objectId: selectedObject.id,
      action: 'color',
      color: color.value,
      prompt: `Изменить цвет ${selectedObject.label.toLowerCase()} на ${color.label.toLowerCase()}.`,
    });
    setActionMode(null);
  };

  const handleCustomRequest = () => {
    const trimmed = customPrompt.trim();
    if (!selectedObject || !trimmed) return;
    addChange({
      id: createId(),
      objectId: selectedObject.id,
      action: 'request',
      prompt: trimmed,
    });
    setCustomPrompt('');
    setActionMode(null);
  };

  const handleReplaceSelect = (option: string) => {
    if (!selectedObject) return;
    addChange({
      id: createId(),
      objectId: selectedObject.id,
      action: 'replace',
      prompt: `Заменить ${selectedObject.label.toLowerCase()} на вариант «${option}», сохранив общий стиль комнаты.`,
    });
    setActionMode(null);
  };

  const handleCanvasPointerDown = async (event: PointerEvent<SVGSVGElement>) => {
    if (!isAddingObject || smartMode !== 'active' || !uploadedImage) return;

    const rect = event.currentTarget.getBoundingClientRect();
    const x = clamp(((event.clientX - rect.left) / rect.width) * 100, 6, 94);
    const y = clamp(((event.clientY - rect.top) / rect.height) * 100, 6, 94);

    setMarkerPoint({ x, y });
    setManualStatus('building');

    try {
      const nextObject = await visionProvider.addManualObject(uploadedImage, { x, y });
      setObjects((current) => [...current, nextObject]);
      setSelectedObjectIds([nextObject.id]);
      setManualStatus('ready');
    } catch (error) {
      setManualStatus('idle');
      setGenerationError(formatError(error));
    } finally {
      setIsAddingObject(false);
      setActionMode(null);
      setManualStatus('idle');
    }
  };

  return (
    <div className="h-full flex flex-col bg-zinc-950">
      <div className="relative z-20 flex items-center justify-between border-b border-zinc-800 px-4 py-3">
        <button onClick={() => setScreen('home')} className="flex items-center gap-2 text-zinc-300 hover:text-white">
          <ArrowLeft size={20} />
          <span className="text-sm font-medium">Editor</span>
        </button>
        <div className="flex items-center gap-2 rounded-full bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
          <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_12px_rgba(52,211,153,.8)]" />
          Smart objects
        </div>
      </div>

      {smartMode === 'analyzing' && (
        <div className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-black/85 p-6 backdrop-blur-xl">
          <div className="flex h-20 w-20 items-center justify-center rounded-[28px] border border-white/10 bg-white/10 shadow-[0_0_60px_rgba(59,130,246,.35)]">
            <Sparkles className="animate-pulse text-cyan-200" size={34} />
          </div>
          <h2 className="mt-6 text-2xl font-semibold text-white">Анализируем комнату...</h2>
          <p className="mt-2 text-sm text-zinc-400">Gemini Vision + SAM2 создают карту объектов</p>
          <div className="mt-8 w-full max-w-[285px] space-y-3">
            {analysisSteps.map((step, index) => {
              const done = index < analysisStep;
              const active = index === analysisStep;
              return (
                <div key={step} className={`flex items-center gap-3 rounded-2xl px-4 py-3 transition-all duration-300 ${done || active ? 'bg-white/10' : 'bg-white/5'}`}>
                  <span className={done || active ? 'text-emerald-300' : 'text-zinc-600'}>
                    {done ? <CheckCircle2 size={18} /> : <Circle size={18} />}
                  </span>
                  <span className={done || active ? 'text-zinc-100' : 'text-zinc-600'}>{step}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="relative min-h-0 flex-1 overflow-hidden bg-black">
        <div className="absolute inset-0">
          {uploadedImage ? (
            <img src={uploadedImage} alt="room" className="h-full w-full object-cover" />
          ) : (
            <div className="flex h-full w-full items-center justify-center bg-zinc-900">
              <div className="text-center text-zinc-500">
                <ImageIcon size={42} className="mx-auto mb-3" />
                <p>No image uploaded</p>
              </div>
            </div>
          )}
        </div>

        {smartMode === 'active' && objects.length > 0 && (
          <svg
            className="absolute inset-0 h-full w-full"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            onPointerDown={handleCanvasPointerDown}
          >
            <defs>
              <filter id="softGlow" x="-30%" y="-30%" width="160%" height="160%">
                <feGaussianBlur stdDeviation="1.2" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>
            {objects.map((object) => {
              const isSelected = selectedObjectIds.includes(object.id);
              const isHovered = hoveredObjectId === object.id;
              const Icon = objectIcons[object.type] || CircleDot;

              return (
                <path
                  key={object.id}
                  d={object.svgPath}
                  fill={isSelected ? 'rgba(59,130,246,.16)' : 'rgba(2,6,23,.08)'}
                  stroke={isSelected ? '#67e8f9' : isHovered ? '#a7f3d0' : 'rgba(255,255,255,.78)'}
                  strokeWidth={isSelected ? 3 : 2}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  vectorEffect="non-scaling-stroke"
                  filter={isSelected || isHovered ? 'url(#softGlow)' : undefined}
                  className="cursor-pointer transition-all duration-300"
                  onPointerEnter={() => setHoveredObjectId(object.id)}
                  onPointerLeave={() => setHoveredObjectId(null)}
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    setSelectedObjectIds((current) => current.includes(object.id) ? current.filter((id) => id !== object.id) : [...current, object.id]);
                    setActionMode(null);
                  }}
                />
              );
            })}
            {isAddingObject && markerPoint && (
              <g>
                <circle cx={markerPoint.x} cy={markerPoint.y} r="3.2" fill="rgba(103,232,249,.22)" stroke="#67e8f9" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
                <circle cx={markerPoint.x} cy={markerPoint.y} r="7" fill="none" stroke="#67e8f9" strokeWidth="1" strokeDasharray="2 2" vectorEffect="non-scaling-stroke" />
              </g>
            )}
          </svg>
        )}

        {smartMode === 'idle' && (
          <div className="absolute inset-0 z-10 flex items-center justify-center bg-black/30 p-6 backdrop-blur-sm">
            <div className="w-full max-w-[290px] rounded-[32px] border border-white/10 bg-zinc-950/75 p-6 shadow-2xl">
              <div className="mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400/20 to-blue-600/20">
                <Sparkles className="text-cyan-200" size={28} />
              </div>
              <h2 className="text-2xl font-semibold text-white">Частичное редактирование</h2>
              <p className="mt-3 text-sm leading-6 text-zinc-400">
                Gemini Vision найдёт объекты, SAM2 построит маски, а редактор подготовит точный payload для генерации.
              </p>
              {analysisError && <p className="mt-3 text-xs text-red-200">{analysisError}</p>}
              <button
                onClick={handleStartSmartEdit}
                disabled={!uploadedImage}
                className="mt-6 flex w-full items-center justify-center gap-2 rounded-2xl bg-white px-5 py-4 font-semibold text-black transition hover:scale-[1.02] disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Sparkles size={18} />
                Начать анализ
              </button>
            </div>
          </div>
        )}

        {isAddingObject && smartMode === 'active' && (
          <div className="absolute left-4 top-4 z-30 rounded-2xl border border-cyan-300/20 bg-black/70 px-4 py-3 text-sm text-cyan-100 shadow-2xl backdrop-blur-xl">
            Нажмите на объект, который нужно добавить
          </div>
        )}

        {manualStatus === 'building' && (
          <div className="absolute bottom-24 left-4 z-30 rounded-2xl border border-emerald-300/20 bg-black/70 px-4 py-3 text-sm text-emerald-100 shadow-2xl backdrop-blur-xl">
            Gemini определяет тип, SAM2 строит маску...
          </div>
        )}

        {smartMode === 'active' && (
          <button
            onClick={() => {
              setIsAddingObject(true);
              setActionMode(null);
            }}
            disabled={isAddingObject}
            className="absolute bottom-4 left-4 z-30 flex items-center gap-2 rounded-full bg-white/95 px-4 py-3 text-sm font-semibold text-black shadow-2xl transition hover:scale-[1.02] disabled:cursor-not-allowed"
          >
            <Plus size={16} />
            Добавить объект
          </button>
        )}

        {smartMode === 'active' && (
          <div
            className="absolute right-4 top-4 bottom-4 z-30 w-[152px] overflow-hidden rounded-[28px] border border-white/10 bg-zinc-950/75 p-3 shadow-2xl backdrop-blur-2xl"
            onPointerDown={(event) => event.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-white">Объекты в комнате</h2>
                <p className="mt-0.5 text-[10px] text-zinc-500">{objects.length} найдено</p>
              </div>
              <button
                onClick={() => {
                  setIsAddingObject(true);
                  setActionMode(null);
                }}
                className="flex h-8 w-8 items-center justify-center rounded-full bg-white/10 text-zinc-200 transition hover:bg-white/20"
              >
                <Plus size={15} />
              </button>
            </div>

            <div className="mt-3 max-h-[285px] space-y-2 overflow-y-auto pr-1">
              {objects.map((object) => {
                const Icon = objectIcons[object.type] || CircleDot;
                const isSelected = selectedObjectIds.includes(object.id);
                const isHovered = hoveredObjectId === object.id;

                return (
                  <button
                    key={object.id}
                    className={`flex w-full items-center gap-2 rounded-2xl p-2 text-left transition-all duration-300 ${isSelected ? 'bg-cyan-400/15 ring-1 ring-cyan-300/40' : isHovered ? 'bg-white/10' : 'bg-white/5 hover:bg-white/10'}`}
                    onPointerEnter={() => setHoveredObjectId(object.id)}
                    onPointerLeave={() => setHoveredObjectId(null)}
                    onClick={() => {
                      setSelectedObjectIds((current) => current.includes(object.id) ? current.filter((id) => id !== object.id) : [...current, object.id]);
                      setActionMode(null);
                    }}
                  >
                    <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${isSelected ? 'bg-cyan-300 text-black' : 'bg-white/10 text-zinc-200'}`}>
                      <Icon size={15} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-xs font-medium text-white">{object.label}</span>
                      <span className="mt-0.5 flex items-center gap-1 text-[10px] text-zinc-500">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                        Готово
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>

            {selectedObject && (
              <div className="mt-3 rounded-3xl border border-white/10 bg-black/30 p-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold text-white">{selectedObject.label}</p>
                    <p className="mt-0.5 text-[10px] text-zinc-500">Выбрано для редактирования</p>
                  </div>
                  <button onClick={() => setSelectedObjectIds([])} className="text-zinc-500 hover:text-white">
                    <X size={14} />
                  </button>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-1.5">
                  <button onClick={() => setActionMode('replace')} className="flex items-center justify-center gap-1 rounded-2xl bg-white/10 px-2 py-2 text-[10px] font-medium text-white transition hover:bg-white/20">
                    <Sparkles size={12} />
                    Заменить
                  </button>
                  <button onClick={handleDeleteObject} className="flex items-center justify-center gap-1 rounded-2xl bg-red-500/15 px-2 py-2 text-[10px] font-medium text-red-200 transition hover:bg-red-500/25">
                    <Trash2 size={12} />
                    Удалить
                  </button>
                  <button onClick={() => setActionMode('color')} className="flex items-center justify-center gap-1 rounded-2xl bg-white/10 px-2 py-2 text-[10px] font-medium text-white transition hover:bg-white/20">
                    <Palette size={12} />
                    Цвет
                  </button>
                  <button onClick={() => setActionMode('request')} className="flex items-center justify-center gap-1 rounded-2xl bg-white/10 px-2 py-2 text-[10px] font-medium text-white transition hover:bg-white/20">
                    <MessageSquare size={12} />
                    Запрос
                  </button>
                </div>

                {actionMode === 'replace' && (
                  <div className="mt-3 space-y-1.5">
                    {getReplacementOptions(selectedObject).map((option) => (
                      <button
                        key={option}
                        onClick={() => handleReplaceSelect(option)}
                        className="w-full rounded-2xl bg-white/10 px-3 py-2 text-left text-[11px] text-zinc-200 transition hover:bg-white/20"
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                )}

                {actionMode === 'color' && (
                  <div className="mt-3 grid grid-cols-4 gap-1.5">
                    {colorOptions.map((color) => (
                      <button
                        key={color.label}
                        onClick={() => handleColorSelect(color)}
                        className="h-8 rounded-2xl border border-white/15 shadow-inner transition hover:scale-105"
                        style={{ background: color.value }}
                        aria-label={color.label}
                      />
                    ))}
                  </div>
                )}

                {actionMode === 'request' && (
                  <div className="mt-3 space-y-2">
                    <textarea
                      value={customPrompt}
                      onChange={(event) => setCustomPrompt(event.target.value)}
                      placeholder="Например: сделать золотым"
                      className="h-16 w-full resize-none rounded-2xl bg-white/10 p-2 text-[11px] text-white placeholder:text-zinc-500 focus:outline-none focus:ring-1 focus:ring-cyan-300/40"
                    />
                    <button
                      onClick={handleCustomRequest}
                      disabled={!customPrompt.trim()}
                      className="flex w-full items-center justify-center gap-1 rounded-2xl bg-cyan-300 px-3 py-2 text-[11px] font-semibold text-black transition hover:bg-cyan-200 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      Добавить запрос
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="relative z-20 border-t border-zinc-800 bg-zinc-950 p-4">
        <div className="space-y-3">
          <textarea
            value={prompt}
            onChange={(event) => setPrompt(event.target.value)}
            placeholder="Соберите запрос по выбранным объектам..."
            className="h-20 w-full resize-none rounded-2xl bg-zinc-900 p-4 text-sm text-white placeholder:text-zinc-500 focus:outline-none focus:ring-1 focus:ring-cyan-300/40"
            lang="ru"
            spellCheck
          />

          {generationError && <p className="text-xs text-red-200">{generationError}</p>}

          {changes.length > 0 ? (
            <div className="rounded-3xl border border-cyan-300/15 bg-cyan-300/10 p-3">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-semibold text-cyan-100">{changes.length} изменений</span>
                <button onClick={() => setChanges([])} className="flex items-center gap-1 text-[11px] text-cyan-200/80 hover:text-cyan-100">
                  <RotateCcw size={12} />
                  Сбросить
                </button>
              </div>
              <div className="max-h-16 space-y-1 overflow-y-auto pr-1 text-[11px] text-zinc-300">
                {changes.map((change) => (
                  <div key={change.id} className="truncate">{change.prompt || change.action}</div>
                ))}
              </div>
              <button
                onClick={handleGenerate}
                className="mt-3 flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-cyan-300 to-blue-500 px-4 py-3 text-sm font-semibold text-black transition hover:scale-[1.02]"
              >
                <Send size={16} />
                Подтвердить и сгенерировать
              </button>
            </div>
          ) : (
            <p className="text-xs leading-5 text-zinc-500">
              Нажмите на объект или добавьте свой маркер — изменения попадут в generation payload.
            </p>
          )}

          <button
            onClick={handleGenerate}
            disabled={!uploadedImage}
            className="flex w-full items-center justify-center gap-2 rounded-2xl bg-white px-5 py-4 font-semibold text-black transition hover:scale-[1.02] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Send size={18} />
            Generate Redesign
          </button>
        </div>
      </div>
    </div>
  );
}
