# Навык: Мобильная разработка на Flutter (develop_mobile_flutter)

Этот навык описывает стандарты, архитектурные паттерны и практики разработки мобильного клиента RoomAI на платформе Flutter.

---

## 1. Архитектура и управление состоянием (State Management)

В качестве основного инструмента управления состоянием используется **Riverpod** (или **BLoC** для строго изолированных модулей).

### Правила организации кода:
1. **Разделение на слои (Clean Architecture):**
   * **Data Layer:** Репозитории и API-клиенты (работа с FastAPI бэкендом, локальная база данных, кэш).
   * **Domain Layer:** Бизнес-модели, сущности (Entity) и юзкейсы (Use Cases).
   * **Presentation Layer:** Riverpod провайдеры (Notifiers), виджеты (UI) и состояния (States).
2. **Иммутабельность состояний:** Все классы состояний должны быть неизменяемыми (`@freezed` или стандартные Dart классы с `copyWith`).

### Пример Riverpod Notifier для управления проектом:
```dart
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:freezed_annotation/freezed_annotation.dart';

part 'project_state.freezed.dart';

@freezed
class ProjectState with _$ProjectState {
  const factory ProjectState.initial() = _Initial;
  const factory ProjectState.loading() = _Loading;
  const factory ProjectState.loaded(Project project) = _Loaded;
  const factory ProjectState.error(String message) = _Error;
}

class ProjectNotifier extends StateNotifier<ProjectState> {
  final ProjectRepository _repository;
  
  ProjectNotifier(this._repository) : super(const ProjectState.initial());

  Future<void> loadProject(String projectId) async {
    state = const ProjectState.loading();
    try {
      final project = await _repository.fetchProject(projectId);
      state = ProjectState.loaded(project);
    } catch (e) {
      state = ProjectState.error(e.toString());
    }
  }
}

final projectProvider = StateNotifierProvider.family<ProjectNotifier, ProjectState, String>((ref, id) {
  return ProjectNotifier(ref.watch(projectRepositoryProvider));
});
```

---

## 2. Интерактивный холст и маскирование (Canvas & Gestures)

Ключевой сценарий RoomAI — выделение пользователем зон для инпейнтинга (редактирования мебели, стен и т.д.).

### Технические требования:
* **CustomPainter:** Используйте для отрисовки маски поверх оригинального изображения комнаты.
* **GestureDetector:** Отслеживает перемещение пальца/стилуса (`onPanStart`, `onPanUpdate`, `onPanEnd`) для создания путей рисования (`Path`).
* **Адаптивность (Scale & Pan):** Холст должен поддерживать масштабирование (pinch-to-zoom) и панорамирование (двумя пальцами), в то время как рисование происходит одним пальцем.

### Пример базового CustomPainter для рисования маски:
```dart
import 'package:flutter/material.dart';

class MaskPainter extends CustomPainter {
  final List<Offset?> points;
  final double strokeWidth;
  final Color maskColor;

  MaskPainter({
    required this.points,
    this.strokeWidth = 20.0,
    this.maskColor = const Color(0x80FF0000), // Полупрозрачный красный
  });

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = maskColor
      ..strokeCap = StrokeCap.round
      ..strokeWidth = strokeWidth
      ..style = PaintingStyle.stroke;

    for (int i = 0; i < points.length - 1; i++) {
      if (points[i] != null && points[i + 1] != null) {
        canvas.drawLine(points[i]!, points[i + 1]!, paint);
      }
    }
  }

  @override
  bool shouldRepaint(covariant MaskPainter oldDelegate) {
    return oldDelegate.points != points || oldDelegate.strokeWidth != strokeWidth;
  }
}
```

---

## 3. Адаптивная верстка (Responsive Layouts)

Мобильное приложение должно корректно отображаться на смартфонах и планшетах (как в портретной, так и в альбомной ориентации).

### Правила:
1. **MediaQuery & LayoutBuilder:** Динамически вычисляйте размеры элементов в зависимости от разрешения.
2. **Разделение экранов:** На больших экранах (планшетах) используйте Master-Detail паттерны (например, слева холст, справа — панель с промптом и настройками). На смартфонах используйте вкладки или выезжающие снизу панели (bottom sheets).
3. **Безопасные зоны:** Всегда оборачивайте интерфейс в `SafeArea`.

---

## 4. Офлайн-кэширование и медиа-менеджмент

Для обеспечения плавного UX и экономии трафика:
* **Кэширование изображений:** Используйте пакет `cached_network_image` для загрузки оригиналов и сгенерированных версий комнат.
* **Локальное хранилище:** Для метаданных проектов и истории версий используйте `Hive` или `ObjectBox` (быстрые NoSQL базы данных для Flutter) либо `sqflite`.
* **Фоновая отправка (Background Tasks):** Приложение должно уметь продолжать отслеживание статуса генерации, если пользователь свернул его. Используйте `workmanager` или SSE/WebSocket соединения с автоматическим реконнектом.

---

## 5. Диплинкинг (Deep Linking)

* Для обмена проектами между пользователями настройте **Firebase Dynamic Links** или стандартные **App Links** (Android) / **Universal Links** (iOS).
* Используйте `go_router` для декларативной маршрутизации в приложении, связывая пути (например, `/project/:id`) с соответствующими экранами.
