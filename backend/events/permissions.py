from rest_framework import permissions

# Permission : utilisateur connecté avec le rôle client
class IsClient(permissions.BasePermission):
    
    
    # Vérifie que l'utilisateur est un client connecté
    def has_permission(self, request, view):
        return bool(
            request.user and 
            request.user.is_authenticated and 
            getattr(request.user, 'role', None) == 'client'
        )

# Permission : réservée aux administrateurs
class IsAdminRole(permissions.BasePermission):
    # Vérifie que l'utilisateur est un administrateur
    def has_permission(self, request, view):
        return bool(
            request.user and 
            request.user.is_authenticated and 
            getattr(request.user, 'role', None) == 'admin'
        )
