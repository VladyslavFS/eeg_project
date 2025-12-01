import { Component, Input, OnChanges, SimpleChanges, ViewChild, ElementRef, AfterViewInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatCardModule } from '@angular/material/card';
import { EpochData } from '../../models/lstm.models';

@Component({
  selector: 'app-training-charts',
  imports: [CommonModule, MatCardModule],
  template: `
    <div class="charts-container" *ngIf="epochsData && epochsData.length > 0">
      <div class="charts-grid">
        <mat-card class="chart-card">
          <mat-card-header>
            <mat-card-title>Loss</mat-card-title>
          </mat-card-header>
          <mat-card-content>
            <canvas #lossCanvas></canvas>
          </mat-card-content>
        </mat-card>

        <mat-card class="chart-card">
          <mat-card-header>
            <mat-card-title>Accuracy</mat-card-title>
          </mat-card-header>
          <mat-card-content>
            <canvas #accuracyCanvas></canvas>
          </mat-card-content>
        </mat-card>

        <mat-card class="chart-card">
          <mat-card-header>
            <mat-card-title>Validation Loss</mat-card-title>
          </mat-card-header>
          <mat-card-content>
            <canvas #valLossCanvas></canvas>
          </mat-card-content>
        </mat-card>

        <mat-card class="chart-card">
          <mat-card-header>
            <mat-card-title>Validation Accuracy</mat-card-title>
          </mat-card-header>
          <mat-card-content>
            <canvas #valAccuracyCanvas></canvas>
          </mat-card-content>
        </mat-card>
      </div>
    </div>
  `,
  styles: [`
    .charts-container {
      margin-top: 20px;
    }

    .charts-grid {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 20px;
    }

    .chart-card {
      mat-card-content {
        padding: 16px;
      }

      canvas {
        width: 100% !important;
        height: 250px !important;
      }
    }

    @media (max-width: 768px) {
      .charts-grid {
        grid-template-columns: 1fr;
      }
    }
  `]
})
export class TrainingChartsComponent implements OnChanges, AfterViewInit {
  @Input() epochsData: EpochData[] = [];
  
  @ViewChild('lossCanvas') lossCanvas!: ElementRef<HTMLCanvasElement>;
  @ViewChild('accuracyCanvas') accuracyCanvas!: ElementRef<HTMLCanvasElement>;
  @ViewChild('valLossCanvas') valLossCanvas!: ElementRef<HTMLCanvasElement>;
  @ViewChild('valAccuracyCanvas') valAccuracyCanvas!: ElementRef<HTMLCanvasElement>;

  private canvasesReady = false;

  ngAfterViewInit(): void {
    this.canvasesReady = true;
    console.log('Training Charts - AfterViewInit, epochsData length:', this.epochsData.length);
    // Delay to ensure DOM is ready
    setTimeout(() => {
      this.drawCharts();
    }, 100);
  }

  ngOnChanges(changes: SimpleChanges): void {
    console.log('Training Charts - OnChanges, epochsData:', this.epochsData);
    if (changes['epochsData'] && this.canvasesReady) {
      setTimeout(() => {
        this.drawCharts();
      }, 100);
    }
  }

  private drawCharts(): void {
    if (!this.epochsData || this.epochsData.length === 0) {
      console.log('No epoch data to display');
      return;
    }

    console.log('Drawing charts with data:', this.epochsData);

    // Sort by epoch
    const sortedData = [...this.epochsData].sort((a, b) => a.epoch - b.epoch);

    this.drawChart(this.lossCanvas, sortedData.map(d => d.loss), 'Loss', '#f44336');
    this.drawChart(this.accuracyCanvas, sortedData.map(d => d.accuracy), 'Accuracy', '#4caf50');
    this.drawChart(this.valLossCanvas, sortedData.map(d => d.val_loss), 'Val Loss', '#ff9800');
    this.drawChart(this.valAccuracyCanvas, sortedData.map(d => d.val_accuracy), 'Val Accuracy', '#2196f3');
  }

  private drawChart(canvasRef: ElementRef<HTMLCanvasElement>, data: number[], label: string, color: string): void {
    if (!canvasRef) return;

    const canvas = canvasRef.nativeElement;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Set canvas size
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);

    // Clear canvas
    ctx.clearRect(0, 0, rect.width, rect.height);

    // Padding
    const padding = 40;
    const chartWidth = rect.width - padding * 2;
    const chartHeight = rect.height - padding * 2;

    // Find min and max values
    const minValue = Math.min(...data);
    const maxValue = Math.max(...data);
    const range = maxValue - minValue || 1;

    // Draw axes
    ctx.strokeStyle = '#e0e0e0';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padding, padding);
    ctx.lineTo(padding, rect.height - padding);
    ctx.lineTo(rect.width - padding, rect.height - padding);
    ctx.stroke();

    // Draw grid lines
    ctx.strokeStyle = '#f5f5f5';
    ctx.lineWidth = 0.5;
    for (let i = 0; i <= 5; i++) {
      const y = padding + (chartHeight / 5) * i;
      ctx.beginPath();
      ctx.moveTo(padding, y);
      ctx.lineTo(rect.width - padding, y);
      ctx.stroke();
    }

    // Draw data line
    if (data.length > 0) {
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.beginPath();

      data.forEach((value, index) => {
        const x = padding + (chartWidth / (data.length - 1 || 1)) * index;
        const normalizedValue = (value - minValue) / range;
        const y = rect.height - padding - normalizedValue * chartHeight;

        if (index === 0) {
          ctx.moveTo(x, y);
        } else {
          ctx.lineTo(x, y);
        }
      });

      ctx.stroke();

      // Draw points
      ctx.fillStyle = color;
      data.forEach((value, index) => {
        const x = padding + (chartWidth / (data.length - 1 || 1)) * index;
        const normalizedValue = (value - minValue) / range;
        const y = rect.height - padding - normalizedValue * chartHeight;

        ctx.beginPath();
        ctx.arc(x, y, 3, 0, Math.PI * 2);
        ctx.fill();
      });
    }

    // Draw labels
    ctx.fillStyle = '#666';
    ctx.font = '12px Arial';
    ctx.textAlign = 'center';

    // X-axis label
    ctx.fillText('Epoch', rect.width / 2, rect.height - 5);

    // Y-axis labels
    ctx.textAlign = 'right';
    for (let i = 0; i <= 5; i++) {
      const value = maxValue - (range / 5) * i;
      const y = padding + (chartHeight / 5) * i;
      ctx.fillText(value.toFixed(3), padding - 5, y + 4);
    }
  }
}
