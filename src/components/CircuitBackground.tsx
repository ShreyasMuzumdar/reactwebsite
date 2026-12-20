import React, { useEffect, useRef } from 'react';
import './CircuitBackground.css';
import { circuit, VIEW_W, VIEW_H } from './circuitPattern';

const CircuitBackground: React.FC = () => {
  const svgRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    if (!svgRef.current) return;
    // Respect the OS "reduce motion" setting: show the circuit fully drawn, no animation
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    const paths = Array.from(svgRef.current.querySelectorAll<SVGGeometryElement>('.st0'));
    const lengths = paths.map((p) => p.getTotalLength());

    const animate = () => {
      // Hide every trace, then draw them all in
      paths.forEach((path, k) => {
        path.style.transition = 'none';
        path.style.strokeDasharray = `${lengths[k]} ${lengths[k]}`;
        path.style.strokeDashoffset = `${lengths[k]}`;
      });
      svgRef.current?.getBoundingClientRect(); // force reflow
      paths.forEach((path) => {
        path.style.transition = 'stroke-dashoffset 5s ease-in-out';
        path.style.strokeDashoffset = '0';
      });
    };

    // Play the draw-in animation 3 times, then leave the circuit fully drawn
    const TOTAL_PLAYS = 3;
    let plays = 1;
    animate();
    const intervalId = setInterval(() => {
      animate();
      plays++;
      if (plays >= TOTAL_PLAYS) clearInterval(intervalId);
    }, 7000);
    return () => clearInterval(intervalId);
  }, []);

  return (
    <div className="circuit-background">
      <svg
        ref={svgRef}
        xmlns="http://www.w3.org/2000/svg"
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
      >
        <g className="circuit-traces">
          {circuit.traces.map((points, k) => (
            <polyline key={k} className="st0" points={points} />
          ))}
        </g>
        <g className="circuit-pads">
          {circuit.pads.map((p, k) =>
            p.via ? (
              <circle key={k} className="st3" cx={p.x} cy={p.y} r="2.4" />
            ) : (
              <circle key={k} className="st1" cx={p.x} cy={p.y} r="2.8" />
            )
          )}
        </g>
      </svg>
    </div>
  );
};

export default CircuitBackground;
