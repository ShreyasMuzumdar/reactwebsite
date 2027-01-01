import React, { useState } from 'react';
import './Projects.css';
import GlareHover from './GlareHover';
import FloatingElement from './FloatingElement';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faPython } from '@fortawesome/free-brands-svg-icons';
import { faVideo, faPrint, faHouse, faHand, faRobot, faGamepad, faSatellite, faCircle } from '@fortawesome/free-solid-svg-icons';

const Projects = (): React.ReactElement => {
  const [activeFilter, setActiveFilter] = useState<string>('Featured');
  const [searchTerm, setSearchTerm] = useState<string>('');

  const iconMap = {
    video: faVideo,
    print: faPrint,
    house: faHouse,
    hand: faHand,
    robot: faRobot,
    gamepad: faGamepad,
    python: faPython,
    satellite: faSatellite,
    chess: faCircle,
  };

  const projects = [
    {
      title: "Hermes AI Assistant",
      description: "High-performance automation hub using Gemini 3.1 Lite and local Llama 3.2 for complex intents and scheduled workflows like weekly newsletters.",
      categories: ["AI & ML", "Raspberry Pi", "Automation", "IoT"],
      icon: 'robot' as const,
      github: "https://github.com/ShreyasMuzumdar",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/hermes-assistant`
    },
    {
      title: "Auto Tracking Camera",
      description: "Developed a camera attachment that tracks and moves to detect and follow faces using Machine Learning and computer vision.",
      categories: ["AI & ML", "Raspberry Pi", "Computer Vision"],
      icon: 'video' as const,
      github: "https://github.com/ShreyasMuzumdar/CameraTrackingSystem",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/auto-tracking-camera`
    },
    {
      title: "3D Printing Manufacturing Control System",
      description: "IoT-based system for real-time monitoring and control of 3D printing processes.",
      categories: ["3D Printing", "IoT", "Arduino"],
      icon: 'print' as const,
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/3d-printing-control`
    },
    {
      title: "Home Automation System",
      description: "Installed a home automation system that connects over 150 smart devices across multiple ecosystems to a single Raspberry Pi server.",
      categories: ["IoT", "Arduino", "Automation"],
      icon: 'house' as const,
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/Home%20Automation%20System`
    },
    {
      title: "Hand Tracking Mouse",
      description: "Developed a program that uses the camera to detect the position of a hand and uses it to move the cursor.",
      categories: ["AI & ML", "Arduino", "Computer Vision"],
      icon: 'hand' as const,
      github: "https://github.com/ShreyasMuzumdar/HandTrackingMouse",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/hand-tracking-mouse`
    },
    {
      title: "Voice Cloning",
      description: "A combined system that pairs my ShreyAI custom-cloned voice with a local voice assistant powered by DeepSeek/Ollama. Runs on Mac/Raspberry Pi to enable natural voice interactions and control of devices.",
      categories: ["AI & ML", "IoT", "Raspberry Pi"],
      icon: 'robot' as const,
      github: "https://github.com/ShreyasMuzumdar/ollama-voice-mac",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/voice-assistant`
    },
    {
      title: "Connect 4 AI Bot",
      description: "Intelligent Connect 4 game featuring an AI opponent powered by the minimax algorithm with alpha-beta pruning.",
      categories: ["AI & ML", "Python"],
      icon: 'chess' as const,
      github: "https://github.com/ShreyasMuzumdar/connect4",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/connect4`,
      demo: "https://shreyasmuzumdar.github.io/connect-4/"
    },
    {
      title: "Python Automations",
      description: "Collection of Python automation tools including QR code generation and file organization. Developed programs that generate QR codes from text input and automatically organize and clean up files.",
      categories: ["Python"],
      icon: 'python' as const,
      github: "https://github.com/ShreyasMuzumdar",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/python-automations`
    },
    {
      title: "Interactive Robot Showcase",
      description: "Used Blender to develop interactive, video game-style webpages for every robot I have worked on. Used to show others how my robots work and to visualize how different mechanisms will work with the rest of the robot.",
      categories: ["3D Modeling", "Web"],
      icon: 'gamepad' as const,
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/robot-showcase`
    },
    {
      title: "Satellite Tracking Project",
      description: "School project that uses MATLAB and Arduino to track the position of a satellite and display it on a real-time GUI. Combines embedded systems with computational modeling for orbital tracking.",
      categories: ["Arduino", "MATLAB"],
      icon: 'satellite' as const,
      github: "https://github.com/ShreyasMuzumdar",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/project-docs/satellite-tracking`
    }
  ];

  // Projects shown by default in the "Featured" view (max 3). Use the exact titles from the list above.
  const featuredTitles = [
    "Satellite Tracking Project",
    "Hermes AI Assistant",
    "Auto Tracking Camera",
  ].slice(0, 3);

  const isFeatured = (title: string) => featuredTitles.includes(title);

  const filterCategories = ["Featured", "All", "AI & ML", "Computer Vision", "Arduino", "IoT", "Automation", "3D Printing", "3D Modeling", "Raspberry Pi","Python"];

  const filteredProjects = projects.filter(project => {
    const matchesCategory =
      activeFilter === 'All' ||
      (activeFilter === 'Featured' ? isFeatured(project.title) : project.categories.includes(activeFilter));
    const matchesSearch = searchTerm === '' || 
      project.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      project.description.toLowerCase().includes(searchTerm.toLowerCase()) ||
      project.categories.some(cat => cat.toLowerCase().includes(searchTerm.toLowerCase()));
    
    return matchesCategory && matchesSearch;
  });

  // In the Featured view, show projects in the order listed in featuredTitles
  if (activeFilter === 'Featured') {
    filteredProjects.sort((a, b) => featuredTitles.indexOf(a.title) - featuredTitles.indexOf(b.title));
  }

  return (
    <section id="projects" className="projects-section">
        <div className="container">
        <h2 className="section-title">
          Projects
        </h2>
        
        <div className="search-container">
          <input
            type="text"
            placeholder="Search projects or categories..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="search-input"
          />
          <span className="search-icon">🔍</span>
        </div>
        
        <div className="filter-section">
          <div className="filter-buttons">
            {filterCategories.map((category) => (
              <button
                key={category}
                className={`filter-btn ${activeFilter === category ? 'active' : ''}`}
                onClick={() => setActiveFilter(category)}
              >
                {category}
                {category === 'Featured' && (
                  <span className="filter-count">
                    {projects.filter(project => isFeatured(project.title)).length}
                  </span>
                )}
                {category !== 'All' && category !== 'Featured' && (
                  <span className="filter-count">
                    {projects.filter(project => project.categories.includes(category)).length}
                  </span>
                )}
                {category === 'All' && (
                  <span className="filter-count">{projects.length}</span>
                )}
              </button>
            ))}
          </div>
          
          {(activeFilter !== 'Featured' || searchTerm !== '') && (
            <button 
              className="clear-filter-btn"
              onClick={() => {
                setActiveFilter('Featured');
                setSearchTerm('');
              }}
            >
              ✕ Clear All Filters
            </button>
          )}
        </div>

        <div className="results-info">
          <p>
            Showing {filteredProjects.length} of {projects.length} projects
            {searchTerm && ` for "${searchTerm}"`}
            {activeFilter !== 'All' && ` in ${activeFilter}`}
          </p>
        </div>

        <div className="projects-grid">
          {filteredProjects.map((project, index) => (
            <GlareHover key={index} className="project-card">
              <div className="project-icon">
                  <FloatingElement 
                    intensity="subtle" 
                    direction="random" 
                    duration={4 + index * 0.5}
                    delay={index * 0.2}
                  >
                    <FontAwesomeIcon icon={iconMap[project.icon]} />
                  </FloatingElement>
                </div>
                <h3 className="project-title">
                  {project.title}
                </h3>
                <p className="project-description">
                  {project.description}
                </p>
                <div className="project-categories">
                  {project.categories.map((category, catIndex) => (
                    <span 
                      key={catIndex} 
                      className={`category-tag ${activeFilter === category ? 'active' : ''}`}
                      onClick={() => setActiveFilter(category)}
                    >
                      {category}
                      </span>
                    ))}
                  </div>
                  <div className="project-links">
                    {project.github && (
                      <a href={project.github} className="project-link" target="_blank" rel="noopener noreferrer">
                        <span>📁</span> Code
                      </a>
                    )}
                    {project.docs && (
                      <a href={project.docs} className="project-link" target="_blank" rel="noopener noreferrer">
                        <span>📖</span> Docs
                      </a>
                    )}
                    {project.demo && (
                      <a href={project.demo} className="project-link" target="_blank" rel="noopener noreferrer">
                        <span>🚀</span> Demo
                      </a>
                    )}
                  </div>
                </GlareHover>
          ))}
        </div>

        {filteredProjects.length === 0 && (
          <div className="no-projects">
            <p>No projects found for the selected category.</p>
          </div>
        )}
      </div>
    </section>
  );
};

export default Projects;
