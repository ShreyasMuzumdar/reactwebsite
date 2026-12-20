import './App.css'
import { ThemeProvider } from './contexts/ThemeContext'
import DockNav from './components/DockNav'
import AboutMe from './components/AboutMe'
import Projects from './components/Projects'
import Robots from './components/Robots'
import Resume from './components/Resume'
import Contact from './components/Contact'
import CircuitBackground from './components/CircuitBackground'

function App() {
  return (
    <ThemeProvider>
      <div className="App">
        <CircuitBackground />
        <DockNav />
        <main>
          <AboutMe />
          <Robots />
          <Projects />
          <Resume />
          <Contact />
        </main>
      </div>
    </ThemeProvider>
  )
}

export default App
