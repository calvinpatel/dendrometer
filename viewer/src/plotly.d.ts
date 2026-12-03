// The 3D-only Plotly bundle ships no types of its own. These are the calls the viewer makes.
declare module 'plotly.js-gl3d-dist-min' {
  /** The page element once Plotly has drawn into it: Plotly adds a way to listen for its events. */
  export interface PlotElement extends HTMLElement {
    on(event: string, handler: (change: Record<string, unknown>) => void): void
  }

  const Plotly: {
    /** Draw into the element, or update what was drawn there before. Resolves with the element. */
    react(element: HTMLElement, traces: object[], layout?: object, config?: object): Promise<PlotElement>
    /** Remove the plot and everything Plotly attached to the element, listeners included. */
    purge(element: HTMLElement): void
  }
  export default Plotly
}