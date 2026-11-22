import { Component, computed, signal } from '@angular/core';

const MAX_FILE_SIZE = 10 * 1024 * 1024;

@Component({
  selector: 'app-root',
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {
  protected readonly documentTypes = ['Laboratory report', 'Discharge summary', 'Referral'];
  protected readonly file = signal<File | null>(null);
  protected readonly documentType = signal('');
  protected readonly error = signal('');
  protected readonly dragging = signal(false);
  protected readonly ready = signal(false);
  protected readonly canContinue = computed(() => this.file() !== null && this.documentType() !== '');

  protected chooseFile(input: HTMLInputElement): void {
    if (input.files?.length) {
      this.selectFiles(input.files);
    }
    input.value = '';
  }

  protected onDragOver(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(true);
  }

  protected onDragLeave(event: DragEvent): void {
    const zone = event.currentTarget as HTMLElement;
    if (!(event.relatedTarget instanceof Node) || !zone.contains(event.relatedTarget)) {
      this.dragging.set(false);
    }
  }

  protected onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(false);
    if (event.dataTransfer?.files.length) {
      this.selectFiles(event.dataTransfer.files);
    }
  }

  protected removeFile(): void {
    this.file.set(null);
    this.error.set('');
    this.ready.set(false);
  }

  protected changeDocumentType(value: string): void {
    this.documentType.set(value);
    this.ready.set(false);
  }

  protected continueReview(event: SubmitEvent): void {
    event.preventDefault();
    if (this.canContinue()) {
      this.ready.set(true);
    }
  }

  protected formatFileSize(bytes: number): string {
    if (bytes < 1024) {
      return `${bytes} B`;
    }
    const kilobytes = bytes / 1024;
    return kilobytes < 1024
      ? `${kilobytes.toLocaleString('en', { maximumFractionDigits: 1 })} KB`
      : `${(kilobytes / 1024).toLocaleString('en', { maximumFractionDigits: 1 })} MB`;
  }

  private selectFiles(files: FileList): void {
    this.removeFile();

    const candidate = files.item(0);
    if (files.length !== 1 || !candidate) {
      this.error.set('Choose one PDF at a time.');
      return;
    }
    if (!/\.pdf$/i.test(candidate.name) || (candidate.type && candidate.type !== 'application/pdf')) {
      this.error.set('Choose a PDF file.');
      return;
    }
    if (candidate.size === 0) {
      this.error.set('This PDF is empty. Choose another file.');
      return;
    }
    if (candidate.size > MAX_FILE_SIZE) {
      this.error.set('The PDF must be 10 MB or smaller.');
      return;
    }

    this.file.set(candidate);
  }
}