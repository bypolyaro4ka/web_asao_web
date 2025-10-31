document.addEventListener("DOMContentLoaded", function () {
    const modalImage = document.getElementById("modalImage");
    const receiptImages = document.querySelectorAll(".receipt-img");
    receiptImages.forEach(img => {
        img.addEventListener("click", () => {
            modalImage.src = img.src;
        });
    });
    const manualModal = document.getElementById('manualModal');
    const receiptGuideLink = document.getElementById('receiptGuideLink');
    if (manualModal) {
        manualModal.addEventListener('show.bs.modal', (event) => {
            const button = event.relatedTarget;
            const idx = button.getAttribute('data-index');
            manualModal.querySelector('#manualIndex').value = idx;
        });
    }
    if (manualModal && receiptGuideLink) {
        const manualModalInstance = bootstrap.Modal.getOrCreateInstance(manualModal);
        const imageModalEl = document.getElementById('imageModal');
        const imageModalInstance = bootstrap.Modal.getOrCreateInstance(imageModalEl);
        receiptGuideLink.addEventListener('click', (event) => {
            event.preventDefault();
            modalImage.src = receiptGuideLink.dataset.image;
            manualModalInstance.hide();
            imageModalInstance.show();
            imageModalEl.addEventListener('hidden.bs.modal', () => {
                manualModalInstance.show();
            }, {once: true});
        });
    }
    const confirmModalEl = document.getElementById('confirmModal');
    const confirmMessage = confirmModalEl ? confirmModalEl.querySelector('#confirmMessage') : null;
    const confirmYes = confirmModalEl ? confirmModalEl.querySelector('#confirmYes') : null;
    const confirmModal = confirmModalEl ? new bootstrap.Modal(confirmModalEl) : null;
    let pendingForm = null;
    let pendingButton = null;
    if (confirmYes && confirmModalEl) {
        confirmYes.addEventListener('click', () => {
            if (pendingForm && pendingButton) {
                pendingForm.setAttribute('data-confirmed', 'true');
                confirmModal.hide();
                pendingButton.click();
            }
        });
        confirmModalEl.addEventListener('hidden.bs.modal', () => {
            pendingForm = null;
            pendingButton = null;
        });
    }


    const dropArea = document.getElementById('drop-area');
    const fileInput = document.getElementById('formFile');
    const previewContainer = document.getElementById('previewContainer');
    const uploadForm = document.querySelector('.upload-block form');

    function updatePreview(files) {
        if (!previewContainer) {
            return;
        }
        previewContainer.innerHTML = '';
        Array.from(files).forEach(file => {
            if (!file.type.startsWith('image/')) {
                return;
            }
            const img = document.createElement('img');
            img.src = URL.createObjectURL(file);
            img.classList.add('img-thumbnail');
            img.onload = () => URL.revokeObjectURL(img.src);
            previewContainer.appendChild(img);
        });
    }

    function autoSubmitUploadForm() {
        if (!uploadForm || !fileInput || !fileInput.files || fileInput.files.length === 0) {
            return;
        }
        if (typeof uploadForm.requestSubmit === 'function') {
            uploadForm.requestSubmit();
        } else {
            const event = new Event('submit', {cancelable: true});
            if (uploadForm.dispatchEvent(event)) {
                uploadForm.submit();
            }
        }
    }

    if (dropArea && fileInput) {
        fileInput.classList.add('d-none');
        dropArea.addEventListener('click', () => fileInput.click());

        dropArea.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropArea.classList.add('dragover');
        });

        dropArea.addEventListener('dragleave', () => {
            dropArea.classList.remove('dragover');
        });

        dropArea.addEventListener('drop', (e) => {
            e.preventDefault();
            dropArea.classList.remove('dragover');
            fileInput.files = e.dataTransfer.files;
            updatePreview(fileInput.files);
            autoSubmitUploadForm();
        });

        fileInput.addEventListener('change', () => {
            updatePreview(fileInput.files);
            autoSubmitUploadForm();
        });
    }

    if (uploadForm) {
        uploadForm.addEventListener('submit', (event) => {
            const fileInput = uploadForm.querySelector('input[type="file"]');
            if (fileInput && fileInput.files.length === 0) {
                event.preventDefault();
                showNotification('Необходимо выбрать файлы.');
                return;
            }
            showNotification('Пожалуйста, подождите — фотографии проходят проверку.');
            const noReceiptsMessage = document.getElementById('noReceiptsMessage');
            if (noReceiptsMessage) {
                noReceiptsMessage.innerHTML = '<div class="spinner-border text-brand" role="status"><span class="visually-hidden">Загрузка...</span></div>';
            }
        });
    }
    document.querySelectorAll('form.delete-form').forEach(form => {
        form.addEventListener('submit', (event) => {
            if (!form.getAttribute('data-confirmed')) {
                event.preventDefault();
                pendingForm = form;
                pendingButton = event.submitter;
                if (confirmMessage) {
                    confirmMessage.textContent = 'Вы уверены, что хотите удалить чек?';
                }
                if (confirmModal) {
                    confirmModal.show();
                }
            } else {
                form.removeAttribute('data-confirmed');
            }
        });
    });
    const reportForm = document.getElementById('reportForm');
    if (reportForm) {
        reportForm.addEventListener('submit', (event) => {
            const action = event.submitter ? event.submitter.value : '';
            const hasReceipts = document.querySelectorAll('.receipt-card').length > 0;
            if ((action === 'save' || action === 'finalize') && !hasReceipts) {
                event.preventDefault();
                showNotification('Необходимо загрузить чеки.');
                return;
            }
            if (action === 'finalize' && !reportForm.getAttribute('data-confirmed')) {
                event.preventDefault();
                pendingForm = reportForm;
                pendingButton = event.submitter;
                if (confirmMessage) {
                    confirmMessage.textContent = 'Сформировать авансовый отчет?';
                }
                if (confirmModal) {
                    confirmModal.show();
                }
                return;
            }
            reportForm.removeAttribute('data-confirmed');
            let message = '';
            if (action === 'save') {
                message = 'Пожалуйста, подождите — авансовый отчет сохраняется.';
            } else if (action === 'finalize') {
                message = 'Пожалуйста, подождите — авансовый отчет формируется.';
            }
            if (message) {
                showNotification(message);
            }
        });
    }
    const toggleReceiptsBtn = document.getElementById('toggleReceipts');
    const extraReceiptsEl = document.getElementById('extraReceipts');
    if (toggleReceiptsBtn && extraReceiptsEl) {
        extraReceiptsEl.addEventListener('shown.bs.collapse', () => {
            toggleReceiptsBtn.textContent = 'Скрыть чеки';
        });
        extraReceiptsEl.addEventListener('hidden.bs.collapse', () => {
            toggleReceiptsBtn.textContent = 'Показать все чеки';
        });
    }
const openScanModalBtn = document.getElementById('openScanModal');
    const scanModalEl = document.getElementById('scanQrModal');
    const scanVideo = document.getElementById('scanQrVideo');
    const scanPreview = document.getElementById('scanQrPreview');
    const scanStatus = document.getElementById('scanQrStatus');
    const scanFallback = document.getElementById('scanQrFallback');
    const scanCaptureBtn = document.getElementById('scanQrCapture');
    const scanAddBtn = document.getElementById('scanQrAdd');
    const scanRetakeBtn = document.getElementById('scanQrRetake');
    const defaultScanStatus = 'Нажмите «Сделать снимок», чтобы добавить QR-код к загрузке чеков.';
    let scanStream = null;
    let capturedBlob = null;
    let capturedUrl = '';

    function updateScanStatus(text) {
        if (scanStatus) {
            scanStatus.textContent = text;
        }
    }

    function setFallbackVisible(visible, message) {
        if (scanFallback) {
            scanFallback.classList.toggle('d-none', !visible);
        }
        if (message) {
            updateScanStatus(message);
        }
    }

    function revokeCapturedUrl() {
        if (capturedUrl) {
            URL.revokeObjectURL(capturedUrl);
            capturedUrl = '';
        }
    }

    function resetScanState() {
        revokeCapturedUrl();
        capturedBlob = null;
        if (scanPreview) {
            scanPreview.src = '';
            scanPreview.classList.add('d-none');
        }
        if (scanAddBtn) {
            scanAddBtn.disabled = true;
            scanAddBtn.classList.add('d-none');
        }
        if (scanRetakeBtn) {
            scanRetakeBtn.disabled = true;
            scanRetakeBtn.classList.add('d-none');
        }
        if (scanCaptureBtn) {
            scanCaptureBtn.disabled = false;
            scanCaptureBtn.classList.remove('d-none');
        }
        setFallbackVisible(false);
        updateScanStatus(defaultScanStatus);
    }

    function stopScanCamera() {
        if (scanStream) {
            scanStream.getTracks().forEach((track) => track.stop());
            scanStream = null;
        }
        if (scanVideo) {
            scanVideo.srcObject = null;
        }
    }

    async function startScanCamera() {
        if (!scanVideo) {
            return;
        }
        if (!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia)) {
            setFallbackVisible(true, 'Ваш браузер не поддерживает работу с камерой. Загрузите фото QR-кода вручную.');
            if (scanCaptureBtn) {
                scanCaptureBtn.disabled = true;
            }
            return;
        }
        try {
            scanStream = await navigator.mediaDevices.getUserMedia({
                video: {
                    facingMode: {ideal: 'environment'},
                },
                audio: false,
            });
            scanVideo.srcObject = scanStream;
            await scanVideo.play().catch(() => undefined);
            setFallbackVisible(false);
            if (scanCaptureBtn) {
                scanCaptureBtn.disabled = false;
            }
            updateScanStatus('Наведите камеру на QR-код и нажмите «Сделать снимок».');
        } catch (error) {
            stopScanCamera();
            setFallbackVisible(true, 'Не удалось получить доступ к камере. Разрешите использование камеры или загрузите фото QR-кода вручную.');
            if (scanCaptureBtn) {
                scanCaptureBtn.disabled = true;
            }
            showNotification('Не удалось получить доступ к камере.');
        }
    }

    if (openScanModalBtn && scanModalEl) {
        openScanModalBtn.addEventListener('click', () => {
            const modalInstance = bootstrap.Modal.getOrCreateInstance(scanModalEl);
            modalInstance.show();
        });
    }

    if (scanModalEl) {
        scanModalEl.addEventListener('shown.bs.modal', () => {
            resetScanState();
            startScanCamera();
        });
        scanModalEl.addEventListener('hidden.bs.modal', () => {
            stopScanCamera();
            resetScanState();
        });
    }

    if (scanCaptureBtn && scanVideo) {
        scanCaptureBtn.addEventListener('click', () => {
            if (!scanStream) {
                showNotification('Камера недоступна.');
                return;
            }
            if (scanVideo.readyState < 2 || !scanVideo.videoWidth || !scanVideo.videoHeight) {
                showNotification('Камера ещё не готова. Подождите несколько секунд.');
                return;
            }
            const canvas = document.createElement('canvas');
            canvas.width = scanVideo.videoWidth;
            canvas.height = scanVideo.videoHeight;
            const context = canvas.getContext('2d');
            if (!context) {
                showNotification('Не удалось обработать изображение с камеры.');
                return;
            }
            context.drawImage(scanVideo, 0, 0, canvas.width, canvas.height);
            canvas.toBlob((blob) => {
                if (!blob) {
                    showNotification('Не удалось сохранить снимок.');
                    return;
                }
                revokeCapturedUrl();
                capturedBlob = blob;
                capturedUrl = URL.createObjectURL(blob);
                if (scanPreview) {
                    scanPreview.src = capturedUrl;
                    scanPreview.classList.remove('d-none');
                }
                if (scanAddBtn) {
                    scanAddBtn.disabled = false;
                    scanAddBtn.classList.remove('d-none');
                }
                if (scanRetakeBtn) {
                    scanRetakeBtn.disabled = false;
                    scanRetakeBtn.classList.remove('d-none');
                }
                if (scanCaptureBtn) {
                    scanCaptureBtn.disabled = true;
                    scanCaptureBtn.classList.add('d-none');
                }
                updateScanStatus('Снимок готов. Добавьте его к загрузке или снимите заново.');
            }, 'image/png');
        });
    }

    if (scanRetakeBtn) {
        scanRetakeBtn.addEventListener('click', () => {
            if (!scanStream) {
                startScanCamera();
            }
            resetScanState();
        });
    }

    if (scanAddBtn && fileInput) {
        scanAddBtn.addEventListener('click', () => {
            if (!capturedBlob) {
                showNotification('Сначала сделайте снимок QR-кода.');
                return;
            }
            if (typeof DataTransfer === 'undefined') {
                showNotification('Ваш браузер не поддерживает автоматическое добавление снимка. Загрузите фото вручную.');
                return;
            }
            const dataTransfer = new DataTransfer();
            Array.from(fileInput.files || []).forEach((file) => {
                dataTransfer.items.add(file);
            });
            const fileName = `qr-scan-${Date.now()}.png`;
            const qrFile = new File([capturedBlob], fileName, {type: 'image/png'});
            dataTransfer.items.add(qrFile);
            fileInput.files = dataTransfer.files;
            updatePreview(fileInput.files);
            showNotification('Снимок QR-кода добавлен к загрузке.');
            const modalInstance = bootstrap.Modal.getOrCreateInstance(scanModalEl);
            modalInstance.hide();
            autoSubmitUploadForm();
        });
    }
});