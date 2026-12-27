// Disposable lab card. The pinned child is trusted local frontend code.
class CalendarLabCard extends HTMLElement {
  setConfig() {}
  set hass(next) {
    if (this.current?.user?.id !== next.user?.id || this.current?.connection !== next.connection || !next.connection.connected) {
      this.replaceChildren();
    }
    this.current = next;
    this.render();
  }
  connectedCallback() { this.render(); }
  disconnectedCallback() { this.replaceChildren(); }
  render() {
    if (!this.isConnected || !this.current?.user || !this.current.connection.connected || this.childElementCount) return;
    const frame = document.createElement('iframe');
    frame.title = 'Calendar lab';
    frame.style.cssText = 'display:block;width:100%;height:85vh;border:0';
    frame.calendarRead = async (kind, range = {}) => {
      if (!this.current?.connection.connected || this.firstElementChild !== frame) throw new Error('Session ended');
      const command = {type:'wall_lab/' + kind};
      if (kind === 'events') Object.assign(command, {start:range.start, end:range.end});
      else if (kind !== 'weather') throw new Error('Unknown read');
      try {
        return await this.current.callWS(command);
      } catch (err) {
        if (err.code === 'unauthorized' && this.firstElementChild === frame) {
          const status = document.createElement('p');
          status.textContent = 'Calendar access denied';
          this.replaceChildren(status);
        }
        throw err;
      }
    };
    frame.src = '/local/lab-calendar.html';
    this.replaceChildren(frame);
  }
}
customElements.define('calendar-lab-card', CalendarLabCard);
