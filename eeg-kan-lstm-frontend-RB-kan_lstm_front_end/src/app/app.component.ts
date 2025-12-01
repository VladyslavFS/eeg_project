import { Component, OnInit, OnDestroy } from '@angular/core';
import { RouterOutlet, RouterLink, RouterLinkActive, Router } from '@angular/router';
import { MatSidenavModule } from '@angular/material/sidenav';
import { MatListModule } from '@angular/material/list';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { CommonModule } from '@angular/common';
import { Subscription } from 'rxjs';
import { TrainingStateService, TrainingState } from './services/training-state.service';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, MatSidenavModule, MatListModule, MatIconModule, MatProgressSpinnerModule, MatProgressBarModule, CommonModule],
  templateUrl: './app.component.html',
  styleUrl: './app.component.scss'
})
export class AppComponent implements OnInit, OnDestroy {
  title = 'angular-app';
  trainingState: TrainingState = {
    isTraining: false,
    trainingType: null,
    jobStatus: null,
    startedAt: null,
    elapsedTime: '00:00:00',
    progressPercent: 0
  };

  private trainingStateSubscription?: Subscription;

  constructor(
    private router: Router,
    private trainingStateService: TrainingStateService
  ) {}

  ngOnInit(): void {
    this.trainingStateSubscription = this.trainingStateService.trainingState$.subscribe(state => {
      this.trainingState = state;
    });
  }

  ngOnDestroy(): void {
    if (this.trainingStateSubscription) {
      this.trainingStateSubscription.unsubscribe();
    }
  }

  isRouteActive(): boolean {
    const currentUrl = this.router.url;
    return currentUrl !== '/' && currentUrl !== '';
  }
}
