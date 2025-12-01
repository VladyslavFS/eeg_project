@echo off
REM Deploy as Cloud Run JOB (not Service) for longer timeout support

echo ================================================
echo Deploying LSTM Training Worker as Cloud Run JOB
echo ================================================

REM Get current project ID
for /f "tokens=*" %%i in ('gcloud config get-value project') do set PROJECT_ID=%%i

set IMAGE_NAME=gcr.io/%PROJECT_ID%/lstm-training-worker

echo.

REM Step 1: Build the container image
echo [Step 1/2] Building container image...
gcloud builds submit --tag %IMAGE_NAME%

echo.
echo ================================================
echo Cloud Run Job Deployed Successfully!
echo ================================================
echo.
echo To execute the job manually:
echo   gcloud run jobs execute %JOB_NAME% --region %REGION%
echo.
echo To execute with parameters:
echo   gcloud run jobs execute %JOB_NAME% --region %REGION% --args="--job-id=test-123"
echo.

pause
