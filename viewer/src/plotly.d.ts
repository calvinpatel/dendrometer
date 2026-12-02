// The 3D-only Plotly bundle ships no types of its own. These are the two calls the viewer makes.
declare module 'plotly.js-gl3d-dist-min' {
  const Plotly: {
    /** Draw into the element, or update what was drawn there before. */
    react(element: HTMLElement, traces: object[], layout?: object, config?: object): Promise<unknown>
    /** Remove the plot and everything Plotly attached to the element. */
    purge(element: HTMLElement): void
  }
  export default Plotly
}