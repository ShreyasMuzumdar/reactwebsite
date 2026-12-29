import { Component, type ReactNode } from 'react';

/** Shows `fallback` when something inside it fails (a model that won't download, for example), so the rest of the page stays. */
export default class ErrorBoundary extends Component<{ fallback: ReactNode; onError?: () => void; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error: unknown) {
    console.error(error);
    this.props.onError?.();
  }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}
