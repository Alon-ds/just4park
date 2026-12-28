import { Component, type ReactNode } from "react";
import { he } from "../i18n/he";

/** Props: the part of the UI to protect. */
interface Props {
  children: ReactNode;
}

/** State: whether a render error was caught. */
interface State {
  hasError: boolean;
}

/** Catches render errors below it and shows a generic error with a retry button instead of a blank page. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  /** React calls this when a child throws; switches to the error view. */
  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  /** Shows the error view with a retry button, or the children when nothing failed. */
  render() {
    if (this.state.hasError) {
      return (
        <div className="stack narrow" role="alert" style={{ padding: "2rem", textAlign: "center" }}>
          <h2>{he.common.genericError}</h2>
          <button type="button" onClick={() => this.setState({ hasError: false })}>
            {he.common.retry}
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
