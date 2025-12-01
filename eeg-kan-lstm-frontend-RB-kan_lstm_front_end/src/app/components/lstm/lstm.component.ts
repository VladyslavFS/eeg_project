import { Component, OnInit, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, NavigationStart } from '@angular/router';
import { FormBuilder, FormGroup, FormArray, Validators, ReactiveFormsModule } from '@angular/forms';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { FileUploadComponent } from '../file-upload/file-upload.component';
import { BottomPanelComponent } from '../bottom-panel/bottom-panel.component';
import { TrainingChartsComponent } from '../training-charts/training-charts.component';
import { LstmService } from '../../services/lstm.service';
import { FirebaseService } from '../../services/firebase.service';
import { TrainingStateService } from '../../services/training-state.service';
import { LstmSetParamsRequest, LstmJobStatus, EpochData } from '../../models/lstm.models';
import { Subscription } from 'rxjs';
import { filter } from 'rxjs/operators';

@Component({
  selector: 'app-lstm',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatButtonModule,
    MatIconModule,
    MatSnackBarModule,
    FileUploadComponent,
    BottomPanelComponent,
    TrainingChartsComponent
  ],
  templateUrl: './lstm.component.html',
  styleUrl: './lstm.component.scss'
})
export class LstmComponent implements OnInit, OnDestroy {
  lstmForm!: FormGroup;
  fileUploaded: boolean = false;
  uploadedFile: File | null = null;
  isLoading: boolean = false;
  isTraining: boolean = false;
  jobId: string | null = null;
  jobStatus: string | null = null;
  startedAt: string | null = null;
  finalMetrics: any = null;
  epochsData: EpochData[] = [];
  
  private jobSubscription?: Subscription;
  private navigationSubscription?: Subscription;
  
  activationOptions = ['sigmoid', 'relu', 'tanh'];
  maxLayers = 100;

  constructor(
    private fb: FormBuilder,
    private lstmService: LstmService,
    private firebaseService: FirebaseService,
    private snackBar: MatSnackBar,
    private router: Router,
    private trainingStateService: TrainingStateService
  ) {}

  ngOnInit(): void {
    this.initForm();
    this.setupNavigationListener();
  }

  ngOnDestroy(): void {
    this.cleanupSubscriptions();
  }

  private cleanupSubscriptions(): void {
    if (this.jobSubscription) {
      this.jobSubscription.unsubscribe();
    }
    if (this.navigationSubscription) {
      this.navigationSubscription.unsubscribe();
    }
  }

  private setupNavigationListener(): void {
    this.navigationSubscription = this.router.events
      .pipe(filter(event => event instanceof NavigationStart))
      .subscribe((event: any) => {
        if (!event.url.includes('/lstm')) {
          this.finalMetrics = null;
          this.epochsData = [];
        }
      });
  }

  initForm(): void {
    this.lstmForm = this.fb.group({
      layers: this.fb.array([this.createLayer()]),
      dropout: [0.1, [Validators.required, Validators.min(0), Validators.max(1)]],
      epochs: [30, [Validators.required, Validators.min(1), Validators.max(1000)]],
      batch_size: [32, [Validators.required, Validators.min(1), Validators.max(100)]],
      test_split_size: [0.2, [Validators.required, Validators.min(0), Validators.max(1)]]
    });
  }

  createLayer(): FormGroup {
    return this.fb.group({
      units: [null, [Validators.required, Validators.min(1), Validators.max(1000)]],
      activation: ['relu', Validators.required]
    });
  }

  get layers(): FormArray {
    return this.lstmForm.get('layers') as FormArray;
  }

  addLayer(): void {
    if (this.layers.length < this.maxLayers) {
      this.layers.push(this.createLayer());
    }
  }

  removeLayer(index: number): void {
    if (this.layers.length > 1) {
      this.layers.removeAt(index);
    }
  }

  onFileUploaded(file: File): void {
    this.uploadedFile = file;
    this.fileUploaded = true;
    this.finalMetrics = null;
    this.epochsData = [];
  }

  onCancel(): void {
    this.lstmForm.reset({
      layers: [{ units: null, activation: 'relu' }],
      dropout: 0.1,
      epochs: 30,
      batch_size: 32,
      test_split_size: 0.2
    });
    // Clear layers array and add one default layer
    while (this.layers.length > 0) {
      this.layers.removeAt(0);
    }
    this.layers.push(this.createLayer());
  }

  onSend(): void {
    // Prevent duplicate submissions
    if (this.isLoading || this.isTraining) {
      return;
    }

    // Validate form and file upload
    if (!this.validateForm()) {
      return;
    }

    this.isLoading = true;
    this.epochsData = [];
    
    const configRequest = this.buildConfigRequest();
    this.setParamsAndStartTraining(configRequest);
  }

  private validateForm(): boolean {
    if (!this.fileUploaded) {
      this.snackBar.open('Please upload a file first.', 'Close', { duration: 3000 });
      return false;
    }
    
    if (!this.lstmForm.valid) {
      this.snackBar.open('Please fill in all required fields correctly.', 'Close', { duration: 3000 });
      return false;
    }
    
    return true;
  }

  private buildConfigRequest(): LstmSetParamsRequest {
    return {
      layers: this.lstmForm.value.layers,
      dropout: this.lstmForm.value.dropout,
      epochs: this.lstmForm.value.epochs,
      batch_size: this.lstmForm.value.batch_size,
      test_split_size: this.lstmForm.value.test_split_size
    };
  }

  private setParamsAndStartTraining(configRequest: LstmSetParamsRequest): void {
    this.lstmService.setParams(configRequest).subscribe({
      next: (response) => {
        if (response.status === 'success') {
          this.snackBar.open('Configuration saved successfully!', 'Close', { duration: 3000 });
          this.startTraining();
        } else {
          this.isLoading = false;
          this.snackBar.open(`Error: ${response.message}`, 'Close', { duration: 5000 });
        }
      },
      error: (error) => {
        console.error('Error setting params:', error);
        this.isLoading = false;
        this.snackBar.open('Failed to save configuration. Please try again.', 'Close', { duration: 5000 });
      }
    });
  }

  private startTraining(): void {
    this.lstmService.train().subscribe({
      next: (response) => {
        if (response.status === 'success' && response.job_id) {
          this.jobId = response.job_id;
          this.snackBar.open('Training job started!', 'Close', { duration: 3000 });
          this.subscribeToJobUpdates(response.job_id);
        } else {
          this.isLoading = false;
          this.snackBar.open(`Training failed: ${response.message}`, 'Close', { duration: 5000 });
        }
      },
      error: (error) => {
        console.error('Error starting training:', error);
        this.isLoading = false;
        this.snackBar.open('Failed to start training. Please try again.', 'Close', { duration: 5000 });
      }
    });
  }

  private subscribeToJobUpdates(jobId: string): void {
    this.jobSubscription = this.firebaseService.subscribeToJob(jobId, 'lstm-train/').subscribe({
      next: (jobStatus: LstmJobStatus) => {
        this.handleJobStatusUpdate(jobStatus);
      },
      error: (error) => {
        console.error('Error subscribing to job updates:', error);
        this.handleTrainingError('Error monitoring job status.');
      }
    });
  }

  private handleJobStatusUpdate(jobStatus: LstmJobStatus): void {
    this.jobStatus = jobStatus.status;
    
    // Store started_at timestamp
    if (jobStatus.started_at && !this.startedAt) {
      this.startedAt = jobStatus.started_at;
    }
    
    // Handle different job statuses
    switch (jobStatus.status) {
      case 'pending':
      case 'running':
      case 'training':
        this.handleTrainingProgress(jobStatus);
        break;
      case 'completed':
      case 'success':
        this.handleTrainingSuccess(jobStatus);
        break;
      case 'failed':
      case 'error':
        this.handleTrainingError(jobStatus.message || 'Training failed');
        break;
    }
  }

  private handleTrainingProgress(jobStatus: LstmJobStatus): void {
    if (!this.isTraining) {
      this.isTraining = true;
    }
    
    // Update progress bar
    const progressPercent = jobStatus.progress_percent || 0;
    this.trainingStateService.updateTrainingState({
      isTraining: true,
      trainingType: 'lstm',
      jobStatus: jobStatus.status,
      startedAt: this.startedAt,
      progressPercent: progressPercent
    });

    // Collect epoch data for charts
    this.collectEpochData(jobStatus);
  }

  private collectEpochData(jobStatus: LstmJobStatus): void {
    // Check if all required epoch data fields are present
    if (jobStatus.epoch !== undefined && 
        jobStatus.loss !== undefined && 
        jobStatus.accuracy !== undefined &&
        jobStatus.val_loss !== undefined &&
        jobStatus.val_accuracy !== undefined) {
      
      const epochData: EpochData = {
        epoch: jobStatus.epoch,
        loss: jobStatus.loss,
        accuracy: jobStatus.accuracy,
        val_loss: jobStatus.val_loss,
        val_accuracy: jobStatus.val_accuracy
      };

      // Update or add epoch data
      const existingIndex = this.epochsData.findIndex(e => e.epoch === epochData.epoch);
      if (existingIndex >= 0) {
        this.epochsData[existingIndex] = epochData;
      } else {
        this.epochsData.push(epochData);
      }
    }
  }

  private handleTrainingSuccess(jobStatus: LstmJobStatus): void {
    this.isLoading = false;
    this.isTraining = false;
    this.trainingStateService.resetTrainingState();
    this.snackBar.open('Training completed successfully!', 'Close', { duration: 3000 });
    
    // Store final metrics
    if (jobStatus.final_metrics) {
      this.finalMetrics = jobStatus.final_metrics;
    }
    
    // Navigate back to file upload and show results
    this.navigateToFileUploadWithMetrics();
    
    // Cleanup subscription
    if (this.jobSubscription) {
      this.jobSubscription.unsubscribe();
    }
  }

  private handleTrainingError(message: string): void {
    this.isLoading = false;
    this.isTraining = false;
    this.trainingStateService.resetTrainingState();
    this.snackBar.open(message, 'Close', { duration: 5000 });
    
    // Cleanup subscription
    if (this.jobSubscription) {
      this.jobSubscription.unsubscribe();
    }
  }

  private navigateToFileUploadWithMetrics(): void {
    this.fileUploaded = false;
    this.uploadedFile = null;
    this.onCancel();
  }
}
