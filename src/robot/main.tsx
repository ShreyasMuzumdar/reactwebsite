import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '../index.css';
import '../App.css';
import { ThemeProvider } from '../contexts/ThemeContext';
import RobotPage from './RobotPage';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <RobotPage />
    </ThemeProvider>
  </StrictMode>,
);