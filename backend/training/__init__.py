"""Paquete de entrenamiento de la Fase 2.

Módulos:
    config              normalización y validación de la configuración
    dataset_loader      carga de imágenes y particiones (con control de fuga)
    preprocessing       tamaño y normalización por pliegue
    augmentation        transformaciones solo de entrenamiento
    model_selector      arquitecturas con transfer learning
    optuna_optimizer    espacios de búsqueda y estudio
    nested_cv           validación cruzada anidada 5×3
    metrics             métricas de evaluación externa
    checkpoint_manager  guardado y carga de pesos
    experiment_logger   persistencia del progreso y los recursos
    explainability      Grad-CAM e Integrated Gradients
    visualization       figuras para los reportes
    train               punto de entrada por línea de comandos
"""
