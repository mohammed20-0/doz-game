from django.db import models
class Player(models.Model):
 name=models.CharField(max_length=64, unique=True)
 wins=models.PositiveIntegerField(default=0)
 losses=models.PositiveIntegerField(default=0)
 def __str__(self): return self.name
class Match(models.Model):
 code=models.SlugField(max_length=32)
 p1_name=models.CharField(max_length=64, blank=True, default='')
 p2_name=models.CharField(max_length=64, blank=True, default='')
 winner=models.IntegerField(null=True, blank=True)
 created_at=models.DateTimeField(auto_now_add=True)
class HeadToHead(models.Model):
 player=models.ForeignKey(Player,on_delete=models.CASCADE,related_name='h2h_as_player')
 opponent_name=models.CharField(max_length=64)
 wins=models.PositiveIntegerField(default=0)
 losses=models.PositiveIntegerField(default=0)
 class Meta:
  unique_together=(('player','opponent_name'),)
