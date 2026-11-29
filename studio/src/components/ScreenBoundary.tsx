import { Component, type ErrorInfo, type ReactNode } from "react";

/**
 * A render error in one screen must never blank the whole application (STUDIO-003: the Settings screen threw
 * on a field the packaged engine reports differently, and React unmounted everything). The boundary keeps the
 * shell (sidebar, title bar, status bar) alive, says what failed in plain words, shows only the error's name and
 * message (no data), and offers the way out. It resets when the screen changes.
 */
interface Props {
  resetKey: string;
  title: string;
  hint: string;
  action: string;
  onAction: () => void;
  children: ReactNode;
}
interface State {
  error: Error | null;
}

export class ScreenBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // The webview console is the only sink; nothing leaves the machine.
    console.error(`screen render error: ${error.name}: ${error.message}`, info.componentStack?.split("\n")[1]?.trim() ?? "");
  }

  componentDidUpdate(prev: Props): void {
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null });
  }

  render(): ReactNode {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div className="screen" role="alert" data-testid="screen-error">
        <h1>{this.props.title}</h1>
        <p className="muted">{this.props.hint}</p>
        <p className="mono small selectable">
          {error.name}: {error.message.slice(0, 300)}
        </p>
        <button type="button" className="btn" onClick={this.props.onAction}>
          {this.props.action}
        </button>
      </div>
    );
  }
}
