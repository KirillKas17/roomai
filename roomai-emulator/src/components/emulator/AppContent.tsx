'use client';

import { useRoomAIStore } from '@/lib/store/useRoomAIStore';
import HomeScreen from '@/components/screens/HomeScreen';
import UploadScreen from '@/components/screens/UploadScreen';
import EditorScreen from '@/components/screens/EditorScreen';
import GenerateScreen from '@/components/screens/GenerateScreen';
import CompareScreen from '@/components/screens/CompareScreen';
import InspectorScreen from '@/components/screens/InspectorScreen';
import HistoryScreen from '@/components/screens/HistoryScreen';
import StylesScreen from '@/components/screens/StylesScreen';
import PremiumScreen from '@/components/screens/PremiumScreen';
import SettingsScreen from '@/components/screens/SettingsScreen';
import LoginScreen from '@/components/screens/LoginScreen';
import BottomNav from '@/components/emulator/BottomNav';

export default function AppContent() {
  const { currentScreen } = useRoomAIStore();

  const renderScreen = () => {
    switch (currentScreen) {
      case 'login': return <LoginScreen />;
      case 'home': return <HomeScreen />;
      case 'upload': return <UploadScreen />;
      case 'editor': return <EditorScreen />;
      case 'generate': return <GenerateScreen />;
      case 'compare': return <CompareScreen />;
      case 'inspector': return <InspectorScreen />;
      case 'history': return <HistoryScreen />;
      case 'styles': return <StylesScreen />;
      case 'premium': return <PremiumScreen />;
      case 'settings': return <SettingsScreen />;
      default: return <HomeScreen />;
    }
  };

  return (
    <div className="relative h-full w-full overflow-hidden bg-zinc-950">
      {renderScreen()}
      {currentScreen !== 'login' && <BottomNav />}
    </div>
  );
}