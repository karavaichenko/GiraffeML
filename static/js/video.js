let selectedVideo = null
let currentVideoTaskId = null
let videoTaskInterval = null
let videoChart = null
let currentVideoId = null

// Обработка выбора видео
function handleVideoSelect(event) {
    selectedVideo = event.target.files[0]
    const processBtn = document.getElementById('processVideoBtn')

    if (selectedVideo) {
        processBtn.disabled = false
        processBtn.textContent = `Обработать: ${selectedVideo.name}`

        const videoPlaceholder = document.getElementById('videoPlaceholder')
        if (videoPlaceholder) {
            videoPlaceholder.style.display = 'none'
        }
    }
}

// Обработка видео
async function processVideo() {
    if (!selectedVideo) return;

    const fps = document.getElementById('fpsSelect').value
    const formData = new FormData()
    formData.append('file', selectedVideo)
    formData.append('fps', fps)

    const videoProgress = document.getElementById('videoProgress')
    const progressFill = document.getElementById('videoProgressFill')
    const progressText = document.getElementById('videoProgressText')
    const processBtn = document.getElementById('processVideoBtn')

    if (videoProgress) videoProgress.style.display = 'block'
    if (progressFill) progressFill.style.width = '0%'
    if (progressText) {
        progressText.textContent = 'Загружаю видео...'
        progressText.className = ''
    }
    if (processBtn) processBtn.disabled = true

    const response = await fetch('/upload_video/', {
        method: 'POST',
        body: formData
    });

    const result = await response.json()

    currentVideoTaskId = result.task_id
    if (progressText) progressText.textContent = 'Видео загружено, начинаю обработку...'

    startVideoTaskPolling(currentVideoTaskId, result.video_id)
}

// Опрос статуса обработки видео
function startVideoTaskPolling(taskId, videoId) {
    if (videoTaskInterval) clearInterval(videoTaskInterval)

    const progressFill = document.getElementById('videoProgressFill')
    const progressText = document.getElementById('videoProgressText')
    const progressPercent = document.getElementById('videoProgressPercent')

    if (progressFill) progressFill.style.width = '0%'
    if (progressPercent) progressPercent.textContent = '0%'
    if (progressText) {
        progressText.textContent = 'Начинаю обработку...'
        progressText.className = 'status-processing'
    }

    let lastProgress = 0
    let completed = false

    videoTaskInterval = setInterval(async () => {
        try {
            const response = await fetch(`/video_task/${taskId}`)
            const taskStatusData = await response.json()

            console.log('Статус задачи:', taskStatusData)

            if (taskStatusData.status === 'SUCCESS') {
                clearInterval(videoTaskInterval)

                if (progressFill) {
                    progressFill.style.width = '100%'
                    progressFill.style.transition = 'width 0.5s ease'
                }
                if (progressPercent) {
                    progressPercent.textContent = '100%'
                }
                if (progressText) {
                    progressText.textContent = '✅ Обработка завершена! Загружаю результаты...'
                    progressText.className = 'status-success'
                }

                updateProgressStages('completed', 100)
                document.title = '✅ Завершено - Детектор жирафов'
                setTimeout(() => {
                    loadVideoResult(videoId)
                }, 1000);

                return;
            }

            if (taskStatusData.status === 'PROGRESS' || taskStatusData.status === 'PROCESSING') {
                if (taskStatusData.result) {
                    const meta = taskStatusData.result
                    const rawProgress = meta.progress || 0
                    const statusText = meta.status || 'Обработка...'
                    const currentFrame = meta.current_frame || 0
                    const totalFrames = meta.total_frames || 0
                    const currentStage = meta.current_stage || ''
                    if (rawProgress > lastProgress) {
                        const increment = Math.min(rawProgress - lastProgress, 5)
                        lastProgress += increment;
                        if (progressFill) {
                            progressFill.style.width = `${lastProgress}%`
                            progressFill.style.transition = 'width 0.3s ease'
                        }
                        if (progressPercent) {
                            progressPercent.textContent = `${Math.round(lastProgress)}%`
                        }
                    }
                    let detailedText = statusText;
                    if (currentFrame > 0 && totalFrames > 0) {
                        const framesPercent = Math.round((currentFrame / totalFrames) * 100)
                        detailedText += ` (кадр ${currentFrame} из ${totalFrames}, ${framesPercent}%)`
                    }
                    if (progressText) {
                        progressText.textContent = detailedText
                        if (rawProgress < 30) {
                            progressText.className = 'status-processing'
                        } else if (rawProgress < 70) {
                            progressText.className = 'status-warning'
                        } else {
                            progressText.className = 'status-success'
                        }
                    }
                    document.title = `🦒 ${Math.round(lastProgress)}% - Детектор жирафов`
                    updateProgressStages(currentStage, rawProgress)
                    const progressDetails = document.getElementById('videoProgressDetails')
                    const taskIdElement = document.getElementById('videoTaskId')
                    if (progressDetails && currentFrame > 0 && totalFrames > 0) {
                        progressDetails.textContent = `Кадр ${currentFrame} из ${totalFrames}`
                    }
                    if (taskIdElement) {
                        taskIdElement.textContent =
                            `Задача: ${taskId} | Прогресс: ${Math.round(rawProgress)}%`
                    }
                }
            }
            // Если задача завершилась с ошибкой
            else if (taskStatusData.status === 'FAILURE') {
                clearInterval(videoTaskInterval)

                if (progressFill) {
                    progressFill.style.width = '100%'
                    progressFill.style.backgroundColor = '#ff4444'
                }
                if (progressPercent) {
                    progressPercent.textContent = 'Ошибка'
                    progressPercent.style.color = '#ff4444'
                }
                if (progressText) {
                    progressText.textContent = '❌ Ошибка при обработке видео'
                    progressText.className = 'status-error'
                }

                document.title = '❌ Ошибка - Детектор жирафов'

                // Разблокируем кнопку
                const processBtn = document.getElementById('processVideoBtn')
                if (processBtn) processBtn.disabled = false

                // Показываем ошибку этапов
                updateProgressStages('error', 0)
            }

        } catch (error) {
            console.error('Ошибка при проверке статуса:', error)
        }
    }, 1500);
}

// Функция для обновления этапов прогресса
function updateProgressStages(currentStage, progress) {
    const stagesElement = document.getElementById('videoProgressStages')
    if (!stagesElement) return;

    const stages = stagesElement.querySelectorAll('div')
    const stageNames = [
        'initialization',
        'extracting_frames',
        'detection',
        'saving_database',
        'completed',
        'error'
    ];

    stagesElement.style.display = 'block'

    stageNames.forEach((stageName, index) => {
        if (stages[index]) {
            const span = stages[index].querySelector('span:last-child')
            if (span) {
                // Обработка завершенных этапов
                if (stageName === currentStage) {
                    if (stageName === 'completed') {
                        span.textContent = '✅'
                        span.style.color = '#4CAF50'
                        stages[index].style.fontWeight = 'bold'
                        stages[index].style.color = '#4CAF50'
                    } else if (stageName === 'error') {
                        span.textContent = '❌'
                        span.style.color = '#ff4444'
                        stages[index].style.fontWeight = 'bold'
                        stages[index].style.color = '#ff4444'
                    } else {
                        span.textContent = `⏳ ${Math.round(progress)}%`
                        span.style.color = '#2196F3'
                        stages[index].style.fontWeight = 'bold'
                        stages[index].style.color = '#2196F3'
                    }
                }
                // Этапы, которые уже завершены
                else if (stageNames.indexOf(stageName) < stageNames.indexOf(currentStage)) {
                    span.textContent = '✓'
                    span.style.color = '#4CAF50'
                    stages[index].style.fontWeight = 'normal'
                    stages[index].style.color = '#4CAF50'
                }
                // Будущие этапы
                else {
                    span.textContent = '⏳'
                    span.style.color = '#888'
                    stages[index].style.fontWeight = 'normal'
                    stages[index].style.color = '#666'
                }
            }
        }
    });
}

// Загрузка результата обработки видео
async function loadVideoResult(videoId) {
    try {
        currentVideoId = videoId

        const resultResponse = await fetch(`/video_result/${videoId}`)

        if (!resultResponse.ok) {
            console.log('Видео еще не готово, пробую еще раз через 5 секунд...')
            setTimeout(() => loadVideoResult(videoId), 5000)
            return;
        }

        const result = await resultResponse.json()

        // Проверяем статус видео
        if (result.status !== 'completed') {
            console.log(`Видео еще в обработке (статус: ${result.status}), жду...`)
            setTimeout(() => loadVideoResult(videoId), 3000)
            return;
        }

        // Обновляем статистику
        const videoStats = document.getElementById('videoStats')
        const noVideoStats = document.getElementById('noVideoStats')

        if (videoStats) videoStats.style.display = 'block'
        if (noVideoStats) noVideoStats.style.display = 'none'

        // Форматируем числа
        const videoDuration = document.getElementById('videoDuration')
        const videoGiraffes = document.getElementById('videoGiraffes')
        const videoFrames = document.getElementById('videoFrames')
        const videoMax = document.getElementById('videoMax')

        if (videoDuration) {
            if (result.duration) {
                const mins = Math.floor(result.duration / 60)
                const secs = Math.floor(result.duration % 60)
                videoDuration.textContent = `${mins}:${secs.toString().padStart(2, '0')}`
            } else {
                videoDuration.textContent = '0:00'
            }
        }

        if (videoGiraffes) videoGiraffes.textContent = result.total_giraffes || 0
        if (videoFrames) videoFrames.textContent = result.processed_frames || result.total_frames || 0
        if (videoMax) videoMax.textContent = result.max_giraffes_per_frame || 0

        // Обновляем график
        if (result.giraffes_by_second && Object.keys(result.giraffes_by_second).length > 0) {
            updateVideoChart(result.giraffes_by_second)
        }

        // Показываем кнопку для отчёта
        const downloadBtn = document.getElementById('downloadReportBtn')
        if (downloadBtn) {
            downloadBtn.style.display = 'inline-block'
        }

        // Обновляем историю
        updateVideoHistory()

    } catch (error) {
        console.error('Ошибка при загрузке результата:', error)
        setTimeout(() => loadVideoResult(videoId), 5000)
    }
}

// Функция скачивания Excel отчета
async function downloadVideoReport() {
    if (!currentVideoId) {
        alert('Нет доступного отчета')
        return;
    }
    const downloadBtn = document.getElementById('downloadReportBtn')
    const originalText = downloadBtn.innerHTML
    downloadBtn.innerHTML = 'Готовлю отчет...'
    downloadBtn.disabled = true;

    const response = await fetch(`/video_results/${currentVideoId}/download_report`)

    if (!response.ok) {
        throw new Error('Ошибка при создании отчета')
    }

    const blob = await response.blob()
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')

    const contentDisposition = response.headers.get('Content-Disposition')
    let filename = `giraffe_report_video_${currentVideoId}.xlsx`

    if (contentDisposition) {
        const match = contentDisposition.match(/filename="?(.+)"?/)
        if (match) {
            filename = match[1]
        }
    }

    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click();
    document.body.removeChild(a)
    window.URL.revokeObjectURL(url)

    downloadBtn.innerHTML = originalText
    downloadBtn.disabled = false

}

// Обновление графика видео
function updateVideoChart(giraffesBySecond) {
    const canvas = document.getElementById('videoChart')
    if (videoChart) {
        videoChart.destroy()
        videoChart = null
    }
    const ctx = canvas.getContext('2d')

    const seconds = Object.keys(giraffesBySecond).map(Number).sort((a, b) => a - b)
    const counts = seconds.map(second => giraffesBySecond[second])

    const labels = seconds.map(second => {
        const minutes = Math.floor(second / 60)
        const remainingSeconds = second % 60
        return `${minutes}:${remainingSeconds.toString().padStart(2, '0')}`
    });

    canvas.style.height = '250px'
    canvas.style.width = '100%'

    videoChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: labels,
            datasets: [{
                label: 'Жирафов в секунду',
                data: counts,
                borderColor: '#667eea',
                backgroundColor: 'rgba(102, 126, 234, 0.1)',
                borderWidth: 2,
                tension: 0.3,
                fill: true,
                pointBackgroundColor: '#667eea',
                pointBorderColor: '#fff',
                pointBorderWidth: 2,
                pointRadius: counts.length > 50 ? 0 : 3,
                pointHoverRadius: 5
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    display: true,
                    position: 'top',
                },
                tooltip: {
                    mode: 'index',
                    intersect: false,
                    callbacks: {
                        label: function(context) {
                            return `Жирафов: ${context.parsed.y}`;
                        }
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    title: {
                        display: true,
                        text: 'Количество жирафов'
                    },
                    ticks: {
                        stepSize: 1,
                        callback: function(value) {
                            if (Number.isInteger(value)) {
                                return value;
                            }
                        }
                    },
                    grid: {
                        color: 'rgba(0, 0, 0, 0.05)'
                    }
                },
                x: {
                    title: {
                        display: true,
                        text: 'Время (мм:сс)'
                    },
                    grid: {
                        color: 'rgba(0, 0, 0, 0.05)'
                    },
                    ticks: {
                        maxTicksLimit: 20,
                        callback: function(value, index, values) {
                            if (values.length > 30) {
                                if (index === 0 || index === values.length - 1 || index % Math.ceil(values.length / 15) === 0) {
                                    return this.getLabelForValue(value);
                                }
                                return '';
                            }
                            return this.getLabelForValue(value);
                        }
                    }
                }
            }
        }
    })
}

// Показ кнопки отчета
function showReportButton(reportUrl) {
    let reportButton = document.getElementById('reportButton')
    if (!reportButton) {
        reportButton = document.createElement('button')
        reportButton.id = 'reportButton'
        reportButton.className = 'btn'
        reportButton.innerHTML = '📊 Скачать отчет Excel'
        reportButton.style.marginTop = '10px'
        reportButton.onclick = () => window.open(reportUrl, '_blank')

        const statsSection = document.querySelector('.stats-section')
        if (statsSection) {
            statsSection.appendChild(reportButton);
        }
    }
    reportButton.style.display = 'inline-block'
}

async function updateVideoHistory() {
    const response = await fetch('/api/video_history')
    const history = await response.json()

    const table = document.getElementById('videoHistoryTable')
    if (!table) return;

    table.innerHTML = ''

    history.forEach(video => {
        const row = document.createElement('tr')
        const date = new Date(video.created_at)
        const formattedDate = date.toLocaleDateString('ru-RU') + ' ' +
                             date.toLocaleTimeString('ru-RU', {hour: '2-digit', minute:'2-digit'})

        const duration = video.duration || 0
        let durationFormatted
        if (duration > 60) {
            const mins = Math.floor(duration / 60)
            const secs = Math.floor(duration % 60)
            durationFormatted = `${mins}:${secs.toString().padStart(2, '0')}`
        } else {
            durationFormatted = `${Math.floor(duration)} сек`
        }

        row.innerHTML = `
            <td>${video.id}</td>
            <td title="${video.filename}">
                ${video.filename.substring(0, 20)}${video.filename.length > 20 ? '...' : ''}
            </td>
            <td>${durationFormatted}</td>
            <td>${video.total_giraffes || 0}</td>
            <td>
                ${video.status === 'completed' ?
                  '<span class="status-success">✓ Завершено</span>' :
                  video.status === 'processing' ?
                  '<span class="status-processing">⏳ Обработка</span>' :
                  '<span class="status-error">✗ Ошибка</span>'}
            </td>
            <td>${formattedDate}</td>
            <td>
                <button class="btn" style="padding: 5px 10px; font-size: 12px;"
                        onclick="viewVideoResult(${video.id})">
                    Просмотр
                </button>
            </td>
        `;
        table.appendChild(row)
    });
}

async function viewVideoResult(videoId) {
    const videoStats = document.getElementById('videoStats')
    const noVideoStats = document.getElementById('noVideoStats')
    const downloadBtn = document.getElementById('downloadReportBtn')

    if (videoStats) videoStats.style.display = 'none'
    if (noVideoStats) noVideoStats.style.display = 'block'
    if (downloadBtn) downloadBtn.style.display = 'none'

    if (videoChart) {
        videoChart.destroy()
        videoChart = null
    }

    await loadVideoResult(videoId);
    document.getElementById('videoStats').scrollIntoView({ behavior: 'smooth' })
}


// Инициализация при загрузке страницы
document.addEventListener('DOMContentLoaded', function() {
    updateVideoHistory()
});
