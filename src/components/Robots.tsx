import React from 'react';
import './Robots.css';
import GlareHover from './GlareHover';

const Robots: React.FC = () => {
  const baseUrl = import.meta.env.BASE_URL;
  
  // newest robot first; docs pages use lowercase addresses on the published docs site
  const ftcRobots = [
    {
      name: "MantisBot",
      description: "MantisBot was our robot during the INTOTHEDEEP season. It uses a camera and differential claw designed to precisely pick up objects with minimal human intervention.",
      image: `${baseUrl}files/MantisBot.png`,
      model3d: `${baseUrl}files/MantisBot.usdz`,
      page3d: "mantisbot",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/mantisbot`,
    },
    {
      name: "BlackBox",
      description: "BlackBox was our robot during the CENTERSTAGE season. We went to the finals of the State Championship and averaged the highest autonomous robot score.",
      image: `${baseUrl}files/BlackBox.png`,
      model3d: `${baseUrl}files/BlackBox.usdz`,
      page3d: "blackbox",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/blackbox`,
    },
    {
      name: "StretchBot",
      description: "Stretch Bot was our robot during the POWERPLAY season. We won the State Championship and had the highest scoring match in the State Championship with 269 points.",
      image: `${baseUrl}files/StretchBot.png`,
      model3d: `${baseUrl}files/StretchBot.usdz`,
      page3d: "stretchbot",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/stretchbot`,
    },
    {
      name: "Shreybot",
      description: "Shreybot is a custom robot project showcasing innovative design and engineering.",
      image: `${baseUrl}files/Shreybot.png`,
      model3d: `${baseUrl}files/Shreybot.usdz`,
      page3d: "shreybot",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/shreybot`,
    },
  ];

  const roverProjects = [
    {
      name: "Watney MKVII",
      description: "The sand-collection auger I designed for Watney MKVII, Northeastern's rover for the University Rover Challenge (URC) and Canadian International Rover Challenge (CIRC). Iterated from an ice-auger drill to a straight-tube design after real sample-yield testing.",
      image: `${baseUrl}files/WatneyMKVII.png`,
      model3d: `${baseUrl}files/WatneyMKVII.usdz`,
      page3d: "watneymkvii",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/watney-mkvii`,
    },
    {
      name: "Watney MKVIII",
      description: "Northeastern's 2026 rover for the University Rover Challenge (URC) and Canadian International Rover Challenge (CIRC): Watney MKVII's chassis with a new swerve drive and a new, longer six-axis arm.",
      image: `${baseUrl}files/WatneyMKVIII.png`,
      page3d: "watneymkviii",
      docs: `https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/watney-mkviii`,
    }
  ];

  const RobotCard = ({ robot, show3d = true }: { robot: { name: string; description: string; image: string; docs: string; model3d?: string; page3d?: string }, show3d?: boolean }) => (
    <GlareHover className="robot-card">
      <div className="robot-image-container">
        <img src={robot.image} alt={robot.name} className="robot-image" />
        {show3d && robot.model3d && !robot.page3d && (
          <div className="image-overlay">
            <a href={robot.model3d} className="view-3d-btn">
              <span>📱</span> View in AR
            </a>
          </div>
        )}
      </div>
      <div className="robot-content">
        <h3 className="robot-name">{robot.name}</h3>
        <p className="robot-description">{robot.description}</p>
        <div className="robot-actions">
          {robot.page3d ? (
            <a href={`${baseUrl}robot.html?id=${robot.page3d}`} className="robot-link primary">
              <span>🕹️</span> Interactive 3D
            </a>
          ) : show3d && robot.model3d && (
            <a href={robot.model3d} className="robot-link primary">
              <span>🥽</span> 3D Preview
            </a>
          )}
          <a href={robot.docs} className="robot-link primary">
            <span>📖</span> Documentation
          </a>
        </div>
      </div>
    </GlareHover>
  );

  return (
    <section id="robots" className="robots-section">
      <div className="container">
        <h2 className="section-title">
          Robots
        </h2>

        <h3 className="robots-subsection-title">Rovers — Watney (URC / CIRC)</h3>
        <div className={`robots-grid ${roverProjects.length === 1 ? 'single-card' : ''}`}>
          {roverProjects.map((robot, index) => (
            <RobotCard key={index} robot={robot} show3d={true} />
          ))}
        </div>

        <h3 className="robots-subsection-title">FTC — Pioneer Robotics (Team 12589)</h3>
        <div className="robots-grid">
          {ftcRobots.map((robot, index) => (
            <RobotCard key={index} robot={robot} show3d={true} />
          ))}
        </div>
      </div>
    </section>
  );
};

export default Robots;
