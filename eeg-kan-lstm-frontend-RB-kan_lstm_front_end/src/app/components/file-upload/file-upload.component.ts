import { Component, EventEmitter, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatCardModule } from '@angular/material/card';

@Component({
  selector: 'app-file-upload',
  imports: [CommonModule, MatButtonModule, MatIconModule, MatCardModule],
  templateUrl: './file-upload.component.html',
  styleUrl: './file-upload.component.scss'
})
export class FileUploadComponent {
  @Output() fileUploaded = new EventEmitter<File>();
  
  selectedFile: File | null = null;
  fileName: string = '';

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files && input.files.length > 0) {
      this.selectedFile = input.files[0];
      this.fileName = this.selectedFile.name;
    }
  }

  onUpload(): void {
    if (this.selectedFile) {
      this.fileUploaded.emit(this.selectedFile);
    }
  }

  clearFile(): void {
    this.selectedFile = null;
    this.fileName = '';
  }
}
