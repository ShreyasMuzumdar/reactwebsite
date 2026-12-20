import Dock, { type DockItemData } from './Dock';
import { useTheme } from '../hooks/useTheme';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import {
  faUser,
  faFolderOpen,
  faRobot,
  faFileLines,
  faEnvelope,
  faSun,
  faMoon,
} from '@fortawesome/free-solid-svg-icons';

const scrollToSection = (sectionId: string) => {
  const element = document.getElementById(sectionId);
  if (!element) return;
  const top = sectionId === 'about' ? 0 : element.offsetTop - 20;
  window.scrollTo({ top, behavior: 'smooth' });
};

const DockNav = () => {
  const { theme, toggleTheme } = useTheme();

  const items: DockItemData[] = [
    { icon: <FontAwesomeIcon icon={faUser} />, label: 'About', onClick: () => scrollToSection('about') },
    { icon: <FontAwesomeIcon icon={faRobot} />, label: 'Robots', onClick: () => scrollToSection('robots') },
    { icon: <FontAwesomeIcon icon={faFolderOpen} />, label: 'Projects', onClick: () => scrollToSection('projects') },
    { icon: <FontAwesomeIcon icon={faFileLines} />, label: 'Resume', onClick: () => scrollToSection('resume') },
    { icon: <FontAwesomeIcon icon={faEnvelope} />, label: 'Contact', onClick: () => scrollToSection('contact') },
    {
      icon: <FontAwesomeIcon icon={theme === 'light' ? faMoon : faSun} />,
      label: theme === 'light' ? 'Dark mode' : 'Light mode',
      onClick: toggleTheme,
      className: 'dock-item-theme',
    },
  ];

  return <Dock items={items} />;
};

export default DockNav;
