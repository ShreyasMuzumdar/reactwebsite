import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '../index.css';
import '../App.css';
import { ThemeProvider } from '../contexts/ThemeContext';
import ErrorBoundary from '../components/ErrorBoundary';
import RobotPage from './RobotPage';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary fallback={<p style={{ padding: '3rem 1.5rem', textAlign: 'center' }}>Something went wrong on this page. <a href="">Reload it</a> to try again.</p>}>
      <ThemeProvider>
        <RobotPage />
      </ThemeProvider>
    </ErrorBoundary>
  </StrictMode>,
);