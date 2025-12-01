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
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { FileUploadComponent } from '../file-upload/file-upload.component';
import { BottomPanelComponent } from '../bottom-panel/bottom-panel.component';
import { KanService } from '../../services/kan.service';
import { FirebaseService } from '../../services/firebase.service';
import { TrainingStateService } from '../../services/training-state.service';
import { KanSetParamsRequest, KanJobStatus } from '../../models/kan.models';
import { Subscription, interval } from 'rxjs';
import { filter } from 'rxjs/operators';

@Component({
  selector: 'app-kan',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatButtonModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSnackBarModule,
    FileUploadComponent,
    BottomPanelComponent
  ],
  templateUrl: './kan.component.html',
  styleUrl: './kan.component.scss'
})
export class KanComponent implements OnInit, OnDestroy {
  kanForm!: FormGroup;
  fileUploaded: boolean = false;
  uploadedFile: File | null = null;
  isLoading: boolean = false;
  isTraining: boolean = false;
  jobId: string | null = null;
  jobStatus: string | null = null;
  startedAt: string | null = null;
  elapsedTime: string = '00:00:00';
  finalMetrics: any = null;
  timerStartTime: number = 0; // Store timer start time in milliseconds
  
  private jobSubscription?: Subscription;
  private timerSubscription?: Subscription;
  private navigationSubscription?: Subscription;
  
  optOptions = ['LBFGS', 'ADAM'];

  constructor(
    private fb: FormBuilder,
    private kanService: KanService,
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
    if (this.timerSubscription) {
      this.timerSubscription.unsubscribe();
    }
    if (this.navigationSubscription) {
      this.navigationSubscription.unsubscribe();
    }
  }

  private setupNavigationListener(): void {
    this.navigationSubscription = this.router.events
      .pipe(filter(event => event instanceof NavigationStart))
      .subscribe((event: any) => {
        // Clear metrics when navigating away from the current route
        if (!event.url.includes('/kan')) {
          this.finalMetrics = null;
        }
      });
  }

  initForm(): void {
    this.kanForm = this.fb.group({
      width: this.fb.array([this.createWidthField()]),
      grid: [3, [Validators.required, Validators.min(1), Validators.max(100)]],
      k: [3, [Validators.required, Validators.min(1), Validators.max(100)]],
      epochs: [10, [Validators.required, Validators.min(1), Validators.max(1000)]],
      batch_size: [32, [Validators.required, Validators.min(1), Validators.max(100)]],
      opt: ['LBFGS', Validators.required]
    });
  }

  createWidthField(): FormGroup {
    return this.fb.group({
      value: [null, [Validators.required, Validators.min(1)]]
    });
  }

  get widthArray(): FormArray {
    return this.kanForm.get('width') as FormArray;
  }

  addWidth(): void {
    this.widthArray.push(this.createWidthField());
  }

  removeWidth(index: number): void {
    if (this.widthArray.length > 1) {
      this.widthArray.removeAt(index);
    }
  }

  onFileUploaded(file: File): void {
    this.uploadedFile = file;
    this.fileUploaded = true;
    this.finalMetrics = null;
  }

  onCancel(): void {
    this.kanForm.reset({
      width: [{ value: null }],
      grid: 3,
      k: 3,
      epochs: 10,
      batch_size: 32,
      opt: 'LBFGS'
    });
    // Clear width array and add one default field
    while (this.widthArray.length > 0) {
      this.widthArray.removeAt(0);
    }
    this.widthArray.push(this.createWidthField());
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
    const configRequest = this.buildConfigRequest();
    this.setParamsAndStartTraining(configRequest);
  }

  private validateForm(): boolean {
    if (!this.fileUploaded) {
      this.snackBar.open('Please upload a file first.', 'Close', { duration: 3000 });
      return false;
    }
    
    if (!this.kanForm.valid) {
      this.snackBar.open('Please fill in all required fields correctly.', 'Close', { duration: 3000 });
      return false;
    }
    
    return true;
  }

  private buildConfigRequest(): KanSetParamsRequest {
    const widthValues = this.widthArray.value.map((w: any) => w.value);
    
    return {
      width: widthValues,
      grid: this.kanForm.value.grid,
      k: this.kanForm.value.k,
      opt: this.kanForm.value.opt,
      epochs: this.kanForm.value.epochs,
      batch_size: this.kanForm.value.batch_size
    };
  }

  private setParamsAndStartTraining(configRequest: KanSetParamsRequest): void {
    this.kanService.setParams(configRequest).subscribe({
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
    this.kanService.train().subscribe({
      next: (response) => {
        console.log('Train response:', response);
        
        if (response.status === 'success' && response.job_id) {
          this.jobId = response.job_id;
          this.snackBar.open('Training job started!', 'Close', { duration: 3000 });
          
          // Step 3: Subscribe to Firebase updates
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
    this.jobSubscription = this.firebaseService.subscribeToJob(jobId, 'kan-train/').subscribe({
      next: (jobStatus: KanJobStatus) => {
        this.handleJobStatusUpdate(jobStatus);
      },
      error: (error) => {
        console.error('Error subscribing to job updates:', error);
        this.handleTrainingError('Error monitoring job status.');
      }
    });
  }

  private handleJobStatusUpdate(jobStatus: KanJobStatus): void {
    this.jobStatus = jobStatus.status;
    
    // Store started_at timestamp
    if (jobStatus.started_at && !this.startedAt) {
      this.startedAt = jobStatus.started_at;
    }
    
    // Handle different job statuses
    switch (jobStatus.status) {
      case 'pending':
        this.handlePendingStatus();
        break;
      case 'running':
        this.handleRunningStatus();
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

  private handlePendingStatus(): void {
    if (!this.isTraining) {
      this.isTraining = true;
      this.trainingStateService.updateTrainingState({
        isTraining: true,
        trainingType: 'kan',
        jobStatus: 'pending',
        startedAt: this.startedAt,
        elapsedTime: '00:00:00'
      });
    }
  }

  private handleRunningStatus(): void {
    if (!this.timerSubscription) {
      this.trainingStateService.updateTrainingState({
        jobStatus: 'running',
        startedAt: this.startedAt
      });
      this.startTimer();
    }
  }

  private handleTrainingSuccess(jobStatus: KanJobStatus): void {
    this.isLoading = false;
    this.isTraining = false;
    this.stopTimer();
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
    this.stopTimer();
    this.trainingStateService.resetTrainingState();
    this.snackBar.open(message, 'Close', { duration: 5000 });
    
    // Cleanup subscription
    if (this.jobSubscription) {
      this.jobSubscription.unsubscribe();
    }
  }

  private startTimer(): void {
    // Set timer start time to current time
    this.timerStartTime = Date.now();
    this.elapsedTime = '00:00:00';
    
    this.timerSubscription = interval(1000).subscribe(() => {
      const now = Date.now();
      const elapsed = Math.floor((now - this.timerStartTime) / 1000);
      
      const hours = Math.floor(elapsed / 3600);
      const minutes = Math.floor((elapsed % 3600) / 60);
      const seconds = elapsed % 60;
      
      this.elapsedTime = `${this.pad(hours)}:${this.pad(minutes)}:${this.pad(seconds)}`;
      
      // Update global state
      this.trainingStateService.updateTrainingState({
        elapsedTime: this.elapsedTime
      });
    });
  }

  private stopTimer(): void {
    if (this.timerSubscription) {
      this.timerSubscription.unsubscribe();
    }
  }

  private pad(num: number): string {
    return num.toString().padStart(2, '0');
  }

  private navigateToFileUploadWithMetrics(): void {
    // Reset form and file upload state
    this.fileUploaded = false;
    this.uploadedFile = null;
    this.onCancel();
    
    // Metrics will be displayed in the template when finalMetrics is set
  }
}
