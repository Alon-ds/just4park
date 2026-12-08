import { Component, type ReactNode } from "react";
import { he } from "../i18n/he";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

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
