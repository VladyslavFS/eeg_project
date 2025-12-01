import { Component, EventEmitter, Output } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';

@Component({
  selector: 'app-bottom-panel',
  imports: [MatButtonModule],
  templateUrl: './bottom-panel.component.html',
  styleUrl: './bottom-panel.component.scss'
})
export class BottomPanelComponent {
  @Output() cancel = new EventEmitter<void>();
  @Output() send = new EventEmitter<void>();

  onCancel(): void {
    this.cancel.emit();
  }

  onSend(): void {
    this.send.emit();
  }
}
